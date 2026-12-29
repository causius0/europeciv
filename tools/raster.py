#!/usr/bin/env python3
"""Rasters on the unified map -> build/raster.npz (0.5 km elevation) + build/raster_hex.json (per 25 km hex)

  elevation  AWS Terrain Tiles (Terrarium, z8), resampled to the 0.5 km raster of tools/geometry.py; sea depths kept
  built, pop JRC GHSL R2023A, 100 m, 2020 epoch. The JRC FTP is down: only the needed windows of the global cloud-optimised
             GeoTIFFs are read from the AWS Open Data mirror with HTTP range requests, cached per country
A pixel counts for the hex of the province it lies in, so built-up land never leaks over a border.

    python3 tools/raster.py
"""
from __future__ import annotations

import concurrent.futures
import datetime
import hashlib
import io
import json
import math
import os
import subprocess
import threading

import numpy as np
import PIL.Image
import requests
import tifffile

from cfg import (BUILD, COUNTRIES, DX, DY, FCOLS, FPH, FPW, FROWS, HEIGHT, KX, KY, LAT0, LON0, ORDER, SHARED, UA, WIDTH, jdump,
                 jload, to_lonlat)

MOLL_A = 6378137.0
Z = 8
GHSL = "https://jrc-ghsl.s3.eu-central-1.amazonaws.com/ghs-{0}/r2023a/54009/100m/2020/GHS_{1}_E2020_GLOBE_R2023A_54009_100_V1_0.tif"


def _meta(path, obj):
    with open(path, "w") as f:
        json.dump(obj, f, indent=1)


def download(url, dest, timeout=120):
    """fetch once; True when the file is there"""
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        return True
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    p = subprocess.run(["curl", "-4", "-sS", "-L", "--fail", "-m", str(timeout), "-A", UA, url, "-o", dest + ".tmp"],
                       capture_output=True)
    if p.returncode or not os.path.getsize(dest + ".tmp"):
        return False
    os.replace(dest + ".tmp", dest)
    return True


# ---------------- Mollweide (ESRI:54009) ----------------
def mollweide_xy(lon: float, lat: float) -> tuple[float, float]:
    lam = math.radians(lon)
    phi = math.radians(lat)
    target = math.pi * math.sin(phi)
    theta = phi
    for _ in range(30):
        f = 2.0 * theta + math.sin(2.0 * theta) - target
        fp = 2.0 + 2.0 * math.cos(2.0 * theta)
        step = f / fp
        theta -= step
        if abs(step) < 1e-12:
            break
    x = (2.0 * math.sqrt(2.0) / math.pi) * MOLL_A * lam * math.cos(theta)
    y = math.sqrt(2.0) * MOLL_A * math.sin(theta)
    return x, y


def mollweide_inv_vec(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Vectorized ESRI:54009 Mollweide -> (lon, lat) degrees."""
    s2r = math.sqrt(2.0) * MOLL_A
    sin_th = np.clip(y / s2r, -1.0, 1.0)
    theta = np.arcsin(sin_th)
    cos_th = np.maximum(np.cos(theta), 1e-12)
    sin_phi = np.clip((2.0 * theta + np.sin(2.0 * theta)) / math.pi, -1.0, 1.0)
    lat = np.degrees(np.arcsin(sin_phi))
    lon = np.degrees(math.pi * x / (2.0 * s2r * cos_th))
    return lon, lat


def country_moll_bbox(bbox: list[float], pad_m: float = 40000.0) -> tuple[float, float, float, float]:
    lon0, lat0, lon1, lat1 = bbox
    xs, ys = [], []
    for lon in np.linspace(lon0, lon1, 9):
        for lat in np.linspace(lat0, lat1, 9):
            x, y = mollweide_xy(float(lon), float(lat))
            xs.append(x)
            ys.append(y)
    return min(xs) - pad_m, min(ys) - pad_m, max(xs) + pad_m, max(ys) + pad_m


# ---------------- HTTP Range COG Window Reader ----------------
class _HTTPRangeFile(io.RawIOBase):
    """Minimal seekable file-like object over HTTP Range requests with block cache."""

    def __init__(self, url: str, block_size: int = 262144):
        self.url = url
        self.block_size = block_size
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": UA})
        head = self.session.head(url, timeout=30, allow_redirects=True)
        head.raise_for_status()
        self.size = int(head.headers["Content-Length"])
        self.pos = 0
        self._cache: dict[int, bytes] = {}
        self._lock = threading.Lock()

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.pos

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        if whence == io.SEEK_SET:
            self.pos = offset
        elif whence == io.SEEK_CUR:
            self.pos += offset
        elif whence == io.SEEK_END:
            self.pos = self.size + offset
        self.pos = max(0, min(self.size, self.pos))
        return self.pos

    def _get_block(self, bidx: int) -> bytes:
        with self._lock:
            if bidx in self._cache:
                return self._cache[bidx]
        start = bidx * self.block_size
        end = min(self.size - 1, start + self.block_size - 1)
        r = self.session.get(self.url, headers={"Range": f"bytes={start}-{end}"}, timeout=60)
        r.raise_for_status()
        data = r.content
        with self._lock:
            if len(self._cache) > 128:
                # evict oldest
                self._cache.pop(next(iter(self._cache)))
            self._cache[bidx] = data
        return data

    def read(self, n: int = -1) -> bytes:
        if self.pos >= self.size:
            return b""
        if n is None or n < 0:
            n = self.size - self.pos
        end_pos = min(self.size, self.pos + n)
        if end_pos - self.pos > self.block_size * 4:
            # Direct range fetch for large contiguous reads (e.g. TileOffsets array)
            r = self.session.get(
                self.url,
                headers={"Range": f"bytes={self.pos}-{end_pos - 1}"},
                timeout=120,
            )
            r.raise_for_status()
            self.pos = end_pos
            return r.content
        out = bytearray()
        cur = self.pos
        while cur < end_pos:
            bidx = cur // self.block_size
            boff = cur % self.block_size
            blk = self._get_block(bidx)
            take = min(end_pos - cur, len(blk) - boff)
            if take <= 0:
                break
            out.extend(blk[boff:boff + take])
            cur += take
        self.pos = cur
        return bytes(out)

    def readinto(self, b) -> int:
        data = self.read(len(b))
        b[:len(data)] = data
        return len(data)


def _geotiff_origin_scale(page: tifffile.TiffPage) -> tuple[float, float, float, float]:
    """Return (x_origin, y_origin, px_w, px_h) from GeoTIFF tags (north-up)."""
    tags = page.tags
    scale = tags[33550].value  # ModelPixelScaleTag (sx, sy, sz)
    tie = tags[33922].value    # ModelTiepointTag (i, j, k, x, y, z)
    px_w = float(scale[0])
    px_h = float(scale[1])
    x0 = float(tie[3]) - float(tie[0]) * px_w
    y0 = float(tie[4]) + float(tie[1]) * px_h
    return x0, y0, px_w, px_h


def fetch_ghsl_cog_window(
    url: str,
    moll_bbox: tuple[float, float, float, float],
    dest_npz: str,
    label: str,
    allow_fetch: bool = True,
) -> dict | None:
    """Fetch only the COG tiles intersecting moll_bbox and cache cropped array to dest_npz."""
    if os.path.exists(dest_npz) and os.path.getsize(dest_npz) > 100:
        z = np.load(dest_npz)
        return {
            "arr": z["arr"],
            "x0": float(z["x0"]),
            "y0": float(z["y0"]),
            "px_w": float(z["px_w"]),
            "px_h": float(z["px_h"]),
            "nodata": float(z["nodata"]) if "nodata" in z else None,
        }
    if not allow_fetch:
        return None

    os.makedirs(os.path.dirname(dest_npz), exist_ok=True)
    print(f"  [ghsl:{label}] reading COG header & intersecting tiles...")
    rf = _HTTPRangeFile(url)
    with tifffile.TiffFile(rf) as tf:
        page = tf.pages[0]
        if not page.is_tiled:
            raise RuntimeError(f"Expected tiled COG for {url}")
        x_orig, y_orig, px_w, px_h = _geotiff_origin_scale(page)
        img_h, img_w = page.shape[:2]
        tw, th = int(page.tilewidth), int(page.tilelength)
        tiles_across = math.ceil(img_w / tw)
        tiles_down = math.ceil(img_h / th)
        offsets = page.dataoffsets
        bytecounts = page.databytecounts
        dtype = page.dtype
        nodata = page.nodata

        mx0, my0, mx1, my1 = moll_bbox
        px0 = max(0, int(math.floor((mx0 - x_orig) / px_w)))
        px1 = min(img_w, int(math.ceil((mx1 - x_orig) / px_w)))
        py0 = max(0, int(math.floor((y_orig - my1) / px_h)))
        py1 = min(img_h, int(math.ceil((y_orig - my0) / px_h)))

        tc0, tc1 = px0 // tw, (px1 - 1) // tw
        tr0, tr1 = py0 // th, (py1 - 1) // th

        # Align cropped window to exact pixel bounds
        out_w = px1 - px0
        out_h = py1 - py0
        fill_val = 0 if nodata is None else nodata
        out = np.full((out_h, out_w), fill_val, dtype=dtype)

        tile_jobs = []
        for tr in range(tr0, tr1 + 1):
            for tc in range(tc0, tc1 + 1):
                tidx = tr * tiles_across + tc
                bc = int(bytecounts[tidx])
                if bc > 0:
                    tile_jobs.append((tr, tc, tidx, int(offsets[tidx]), bc))

        print(f"  [ghsl:{label}] window {out_w}x{out_h} px ({len(tile_jobs)} non-empty tiles)")

        # Fetch tiles concurrently using per-thread Session
        tls = threading.local()

        def _fetch_tile(job):
            tr, tc, tidx, off, bc = job
            sess = getattr(tls, "sess", None)
            if sess is None:
                sess = requests.Session()
                sess.headers.update({"User-Agent": UA})
                tls.sess = sess
            for attempt in range(3):
                try:
                    r = sess.get(url, headers={"Range": f"bytes={off}-{off + bc - 1}"}, timeout=60)
                    r.raise_for_status()
                    return tr, tc, tidx, r.content
                except Exception:
                    if attempt == 2:
                        raise
            return tr, tc, tidx, b""

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            for tr, tc, tidx, raw_bytes in ex.map(_fetch_tile, tile_jobs):
                if not raw_bytes:
                    continue
                dec, _, _ = page.decode(raw_bytes, tidx)
                tile_arr = np.squeeze(dec)
                # Tile pixel bounds in global image
                tx0 = tc * tw
                ty0 = tr * th
                tx1 = min(img_w, tx0 + tile_arr.shape[1])
                ty1 = min(img_h, ty0 + tile_arr.shape[0])
                # Intersection with [px0..px1, py0..py1]
                ix0, iy0 = max(px0, tx0), max(py0, ty0)
                ix1, iy1 = min(px1, tx1), min(py1, ty1)
                if ix1 > ix0 and iy1 > iy0:
                    out[iy0 - py0:iy1 - py0, ix0 - px0:ix1 - px0] = tile_arr[
                        iy0 - ty0:iy1 - ty0, ix0 - tx0:ix1 - tx0
                    ]

    crop_x0 = x_orig + px0 * px_w
    crop_y0 = y_orig - py0 * px_h
    tmp = dest_npz + ".tmp.npz"
    np.savez_compressed(
        tmp,
        arr=out,
        x0=np.float64(crop_x0),
        y0=np.float64(crop_y0),
        px_w=np.float64(px_w),
        px_h=np.float64(px_h),
        nodata=np.float64(nodata if nodata is not None else -9999.0),
    )
    os.replace(tmp, dest_npz)

    b = os.path.getsize(dest_npz)
    h = hashlib.sha256(open(dest_npz, "rb").read()).hexdigest()
    _meta(dest_npz + ".meta.json", {
        "url": url,
        "retrieved": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "bytes": b,
        "sha256": h,
        "shape": list(out.shape),
        "tiles_fetched": len(tile_jobs),
    })
    print(f"  [ghsl:{label}] saved {dest_npz} ({b:,} B)")
    return {
        "arr": out,
        "x0": crop_x0,
        "y0": crop_y0,
        "px_w": px_w,
        "px_h": px_h,
        "nodata": float(nodata) if nodata is not None else None,
    }



def fine_index(x, y):
    """fine hex containing each map point (km arrays)"""
    best, bd = np.full(x.shape, -1, np.int32), np.full(x.shape, np.inf)
    r0 = np.floor(y / FPH).astype(np.int32)
    for dr in (0, 1):
        row = r0 + dr
        off = np.where(row % 2 == 1, FPW / 2, 0.0)
        col = np.rint((x - off) / FPW).astype(np.int32)
        d = (col * FPW + off - x) ** 2 + (row * FPH - y) ** 2
        ok = (row >= 0) & (row < FROWS) & (col >= 0) & (col < FCOLS) & (d < bd)
        best[ok], bd[ok] = (row * FCOLS + col)[ok], d[ok]
    return best


def elevation(px):
    cache = os.path.join(BUILD, "raster.npz")
    if os.path.exists(cache):
        return np.load(cache)["elev"]
    w, h = int(WIDTH / px), int(HEIGHT / px)
    lon, _ = to_lonlat((np.arange(w) + .5) * px, 0)
    _, lat = to_lonlat(0, (np.arange(h) + .5) * px)
    n = 2 ** Z
    tx = (lon + 180) / 360 * n
    ty = (1 - np.arcsinh(np.tan(np.radians(lat))) / np.pi) / 2 * n
    tiles = [(a, b) for a in range(int(tx.min()), int(tx.max()) + 1) for b in range(int(ty.min()), int(ty.max()) + 1)]
    name = lambda a, b: os.path.join(SHARED, "aws_terrain", f"t{Z}_{a}_{b}.png")
    with concurrent.futures.ThreadPoolExecutor(8) as ex:
        ok = list(ex.map(lambda t: download(f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{Z}/{t[0]}/{t[1]}.png", name(*t)), tiles))
    assert all(ok), [t for t, o in zip(tiles, ok) if not o]
    out = np.zeros((h, w), np.float32)
    for a, b in tiles:
        c = np.nonzero(tx.astype(int) == a)[0]
        r = np.nonzero(ty.astype(int) == b)[0]
        if not len(c) or not len(r):
            continue
        im = np.asarray(PIL.Image.open(name(a, b)).convert("RGB")).astype(np.float32)
        t = im[..., 0] * 256 + im[..., 1] + im[..., 2] / 256 - 32768
        out[np.ix_(r, c)] = t[np.ix_(((ty[r] - b) * 256).astype(int), ((tx[c] - a) * 256).astype(int))]
    np.savez_compressed(cache, elev=out)
    print("terrain tiles:", len(tiles))
    return out


def ghsl(iso, kind):
    """-> x km, y km, value of every 500 m block in the country's window"""
    w = fetch_ghsl_cog_window(GHSL.format(kind.lower().replace("_", "-"), kind), country_moll_bbox(COUNTRIES[iso]["bbox"]),
                              os.path.join(SHARED, "jrc_ghsl", f"{'built' if 'BUILT' in kind else 'pop'}_{iso.lower()}.npz"), f"{kind}:{iso}")
    a = w["arr"].astype(np.float32)
    a[(a < 0) | (a == (w["nodata"] if w["nodata"] is not None else -1)) | (a > 1e6)] = 0
    k = 5
    h, ww = a.shape[0] // k * k, a.shape[1] // k * k
    s = a[:h, :ww].reshape(h // k, k, ww // k, k).sum((1, 3))
    mx = w["x0"] + (np.arange(ww // k) + .5) * k * w["px_w"]
    my = w["y0"] - (np.arange(h // k) + .5) * k * w["px_h"]
    gx, gy = np.meshgrid(mx, my)
    lon, lat = mollweide_inv_vec(gx, gy)
    return (lon - LON0) * KX + DX, (LAT0 - lat) * KY + DY, s


def main():
    ro = np.load(os.path.join(BUILD, "raster_owner.npz"))
    nut, px = ro["nut"].astype(np.int32), float(ro["px"])
    elev = elevation(px)
    lat = np.load(os.path.join(BUILD, "lattice.npz"))
    parent, owner = lat["parent"], lat["owner"]
    geo = jload(os.path.join(BUILD, "geo_base.json"))
    P, M = len(geo["provinces"]), len(geo["cell_owner"])
    cty = np.array([ORDER.index(p["country"]) for p in geo["provinces"]])
    h, w = nut.shape
    xs, ys = np.meshgrid((np.arange(w) + .5) * px, (np.arange(h) + .5) * px)
    ok = nut.ravel() > 0
    f = fine_index(xs.ravel()[ok], ys.ravel()[ok])
    own_hex = nut.ravel()[ok] - 1
    # a sliver of coast or an exclave (Melilla) may fall outside every hex of its province: count it at the capital
    capital = np.array([p["fine"] for p in geo["provinces"]])
    f = np.where(owner[f] >= 0, f, capital[own_hex])
    use = owner[f] >= 0
    c = parent[f[use]]
    e = np.maximum(elev.ravel()[ok][use], 0).astype(np.float64)
    n = np.bincount(c, minlength=M)
    m = np.bincount(c, e, M) / np.maximum(n, 1)
    sd = np.sqrt(np.maximum(np.bincount(c, e * e, M) / np.maximum(n, 1) - m * m, 0))
    mx = np.zeros(M)
    np.maximum.at(mx, c, e)
    built, pop = np.zeros(M), np.zeros(M)
    totals = {}
    for i, iso in enumerate(ORDER):
        for kind, acc in (("BUILT_S", built), ("POP", pop)):
            x, y, v = ghsl(iso, kind)
            inside = (x >= 0) & (y >= 0) & (x < w * px) & (y < h * px) & (v > 0)
            x, y, v = x[inside], y[inside], v[inside].astype(np.float64)
            o = nut[(y / px).astype(int), (x / px).astype(int)] - 1
            t = (o >= 0) & (cty[np.maximum(o, 0)] == i)
            ff = fine_index(x[t], y[t])
            ff = np.where(owner[ff] >= 0, ff, capital[o[t]])
            good = owner[ff] >= 0
            cc = parent[ff[good]]
            own = np.array(geo["cell_owner"])[cc]
            same = cty[own] == i
            np.add.at(acc, cc[same], v[t][good][same])
            totals[iso, kind] = v[t].sum()
    print({f"{a} {b}": f"{v:,.0f}" for (a, b), v in totals.items()})
    area = n * px * px
    jdump({str(k): {"elev": round(float(m[k]), 1), "emax": round(float(mx[k])), "sd": round(float(sd[k]), 1), "land_km2": round(float(area[k]), 1),
                    "built_pct": round(min(100.0, float(built[k]) / 1e4 / max(area[k], 1)), 3), "ghs_pop": round(float(pop[k]))}
           for k in np.nonzero(n)[0]}, os.path.join(BUILD, "raster_hex.json"))


if __name__ == "__main__":
    main()

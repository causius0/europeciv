#!/usr/bin/env python3
"""Rivers and lakes as vector overlays -> world.json["rivers"], world.json["lakes"]

Natural Earth 10m centrelines (world + Europe supplement), clipped to where they run through Italy, France or Spain or along their
borders: the map shows the neighbours as quiet land, so the Vltava and the Tagus below Alcantara are not drawn. A river keeps its
short passages outside (gaps up to 25 km), so the Rhine and the Bidasoa stay whole.
"""
import io, os, zipfile

import numpy as np
import shapefile
from scipy import ndimage

from cfg import BUILD, DATA, HEIGHT, SHARED, WIDTH, jdump, jload, to_km
from geometry import our_lakes

NEAR, GAP = 3.0, 25.0


def simplify(p, tol):
    """Douglas-Peucker on an (n, 2) array; closed rings are split at the vertex farthest from the start"""
    if len(p) < 3:
        return p
    if np.hypot(*(p[0] - p[-1])) < 1e-9:
        far = int(np.hypot(*(p - p[0]).T).argmax())
        if 0 < far < len(p) - 1:
            return np.vstack([simplify(p[:far + 1], tol)[:-1], simplify(p[far:], tol)])
    keep, stack = np.zeros(len(p), bool), [(0, len(p) - 1)]
    keep[[0, -1]] = True
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        d = p[b] - p[a]
        q = p[a + 1:b] - p[a]
        e = np.abs(d[1] * q[:, 0] - d[0] * q[:, 1]) / (np.hypot(*d) or 1e-9)
        i = int(e.argmax())
        if e[i] > tol:
            keep[a + 1 + i] = True
            stack += [(a, a + 1 + i), (a + 1 + i, b)]
    return p[keep]


def dense(p, step=2.0):
    out = [p[:1]]
    for a, b in zip(p[:-1], p[1:]):
        n = max(1, int(np.hypot(*(b - a)) // step))
        out.append(a + (b - a) * (np.arange(1, n + 1) / n)[:, None])
    return np.vstack(out)


def main():
    r = np.load(os.path.join(BUILD, "raster_owner.npz"))
    px = float(r["px"])
    near = ndimage.distance_transform_edt(r["nut"] == 0) * px <= NEAR
    rivers = []
    for name in ("ne_10m_rivers_lake_centerlines", "ne_10m_rivers_europe"):
        z = zipfile.ZipFile(os.path.join(SHARED, "natural_earth", name + ".zip"))
        base = [f for f in z.namelist() if f.endswith(".shp")][0][:-4]
        rd = shapefile.Reader(**{k: io.BytesIO(z.read(f"{base}.{k}")) for k in ("shp", "dbf", "shx")})
        for sr in rd.iterShapeRecords():
            b = sr.shape.bbox
            if b[2] < -12 or b[0] > 21.5 or b[3] < 33.5 or b[1] > 53:
                continue
            rec = sr.record.as_dict()
            k = rec.get("scalerank")
            rank = 2 if k is None or k > 9 else 1 if k > 6 else 0
            ends = list(sr.shape.parts) + [len(sr.shape.points)]
            for s, e in zip(ends[:-1], ends[1:]):
                p = np.array(sr.shape.points[s:e], float)
                p = dense(np.column_stack(to_km(p[:, 0], p[:, 1])))
                x, y = p.T
                ok = (x >= 0) & (x < WIDTH) & (y >= 0) & (y < HEIGHT)
                on = np.zeros(len(p), bool)
                on[ok] = near[(y[ok] / px).astype(int), (x[ok] / px).astype(int)]
                i = np.nonzero(on)[0]
                if not len(i):
                    continue
                cum = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
                for run in np.split(i, np.nonzero(np.diff(cum[i]) > GAP)[0] + 1):
                    if cum[run[-1]] - cum[run[0]] < 4:
                        continue
                    q = simplify(p[run[0]:run[-1] + 1], 0.35)
                    rivers.append({"name": rec.get("name") or rec.get("name_en") or "", "rank": rank, "pts": np.round(q, 1).ravel().tolist()})
    lakes = [{"name": n, "rings": [np.round(simplify(g, 0.25), 1).ravel().tolist() for g in rings if len(g) > 3]} for n, rings in our_lakes(r["nut"])]
    path = os.path.join(DATA, "world.json")
    w = jload(path)
    w["rivers"], w["lakes"] = rivers, lakes
    jdump(w, path)
    names = {x["name"] for x in rivers}
    print(len(rivers), "river lines;", {n: any(n in x for x in names) for n in
          ("Po", "Arno", "Tevere", "Loire", "Seine", "Rhône", "Garonne", "Ebro", "Tajo", "Duero", "Guadalquivir")}, len(lakes), "lakes",
          sorted(x["name"] for x in lakes if x["name"]))


if __name__ == "__main__":
    main()

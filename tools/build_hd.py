#!/usr/bin/env python3
"""Drawing lattice (what the map looks like) -> site/data/world_hd.json

One contiguous pointy-top lattice (r = 25/3 km) over Iberia, France and Italy. Statistics stay on the 25 km hexes (`parent`).
kind 0 sea / 1 lake / 2 Italy, France, Spain / 3 foreign land, owner and parent come from tools/geometry.py; this step adds
  elev emax  mean and max elevation, m (sea: depth)   AWS Terrain Tiles, 19 samples per hex
  relief     0 flat 1 hills 2 mountains 3 high peaks   elevation range inside the hex
  cover      land-cover class for the painted terrain, from elevation, latitude, rainfall and urban extents
Arrays are run-length encoded ([value, count, ...]); the browser expands them (render/hd.js).
"""
import math, os, warnings

import numpy as np

import climate
from cfg import (BUILD, COLS, DATA, DX, DY, FCOLS, FPH, FPW, FROWS, KX, KY, LAT0, LON0, ORDER, ROWS, jdump, jload, r, to_lonlat)

warnings.simplefilter("ignore", RuntimeWarning)


def rle(a):
    out = []
    for v in np.asarray(a).astype(int).tolist():
        if out and out[-2] == v:
            out[-1] += 1
        else:
            out += [v, 1]
    return out


def main():
    L = np.load(os.path.join(BUILD, "lattice.npz"))
    owner, parent, lake, urban = L["owner"], L["parent"], L["lake"], L["urban"]
    elev = np.load(os.path.join(BUILD, "raster.npz"))["elev"]
    px = float(np.load(os.path.join(BUILD, "raster_owner.npz"))["px"])
    geo = jload(os.path.join(BUILD, "geo_base.json"))
    cty = np.array([ORDER.index(p["country"]) for p in geo["provinces"]] + [-1])
    N = len(owner)
    i = np.arange(N)
    cx = (i % FCOLS) * FPW + np.where((i // FCOLS) % 2 == 1, FPW / 2, 0)
    cy = (i // FCOLS) * FPH
    off = [(0, 0)] + [(rad * math.cos(2 * math.pi * (k + .5) / n), rad * math.sin(2 * math.pi * (k + .5) / n))
                      for n, rad in ((6, .45 * r), (12, .82 * r)) for k in range(n)]
    h, w = elev.shape
    e = np.stack([elev[np.clip(((cy + b) / px).astype(int), 0, h - 1), np.clip(((cx + a) / px).astype(int), 0, w - 1)] for a, b in off], 1)
    land = np.where(e > 0.5, e, np.nan)
    any_land = np.isfinite(land).any(1)
    isl = (owner >= 0) | (owner == -3)
    e_mean = np.where(isl, np.where(any_land, np.nanmean(land, 1), 1), np.minimum(e.mean(1), -1))
    e_max = np.where(isl & any_land, np.nanmax(land, 1), e_mean)
    e_min = np.where(isl & any_land, np.nanmin(land, 1), e_mean)
    frac = (e > 0.5).mean(1)
    kind = np.where(lake, 1, np.where(owner >= 0, 2, np.where(owner == -3, 3, 0)))
    rng = e_max - e_min
    relief = np.zeros(N, int)
    relief[(rng > 180) | (e_max > 600)] = 1
    # the high, flat Meseta and the Causses are plateaux, not hill country
    relief[(rng <= 180) & (e_max > 600) & (e_max < 1300) & (cty[owner] != 0)] = 0
    relief[(e_max > 1400) | (rng > 700)] = 2
    relief[(e_max > 1400) & (e_max < 1900) & (rng < 260) & (cty[owner] == 2)] = 1
    relief[e_max > 2700] = 3
    hh = (i * 2654435761) % 2 ** 32 / 2 ** 32              # deterministic per-hex variety
    lon, lat = to_lonlat(cx, cy)
    rain = climate.at(lon, lat)[1]
    rain = np.where(np.isfinite(rain), rain, 700)
    cover = np.full(N, 7)
    north = lat > 41.8
    hills, mont = (e_mean > 250) & (e_mean <= 900), (e_mean > 900) & (e_mean <= 1700)
    cover[hills & north] = np.where(hh[hills & north] < .55, 1, 6)
    cover[hills & ~north] = np.where(hh[hills & ~north] < .6, 4, 6)
    cover[mont & north] = np.where(e_mean[mont & north] > 1300, 2, 3)
    cover[mont & ~north] = np.where(hh[mont & ~north] < .65, 1, 4)
    cover[(e_mean <= 250) & (lat < 40.2) & (hh < .35)] = 4
    w_ = cty[owner] > 0                                    # France and Spain (and their neighbours): rainfall decides
    w_ |= (owner == -3) & (lon < 6.5)
    def put(m, a, p, b, q=2.0, c=0):
        m = m & w_
        cover[m] = np.where(hh[m] < p, a, np.where(hh[m] < q, b, c or b))
    wet, dry = rain >= 850, rain < 560
    low = e_mean <= 250
    put(low & wet, 6, .45, 1, .68, 7)                      # bocage of Bretagne, Normandie, Galicia: pasture, woods, fields
    put(low & ~wet & ~dry, 7, .74, 1, .88, 6)              # Beauce, Picardie, Aquitaine: open farmland
    put(low & dry, 7, .55, 4)                              # Ebro, Guadalquivir, Mediterranean shore: crops and garrigue
    put(hills & wet, 1, .5, 6, .85, 3)                     # Limousin, Morvan, Cantabrian foothills
    put(hills & ~wet & ~dry, 7, .38, 1, .7, 6)
    put(hills & dry, 7, .5, 4)                             # Meseta: cereal steppe and holm-oak scrub
    put(mont & wet, 3, .6, 2, .8, 6)                       # Massif Central, Jura, Pyrenean flanks
    put(mont & ~wet, 4, .34, 3, .7, 7)
    landes = w_ & (lat > 43.75) & (lat < 44.85) & (lon > -1.35) & (lon < -0.35) & (cty[owner] == 1)
    cover[landes & (hh < .85)] = 2                         # Landes de Gascogne, western Europe's largest planted pine forest
    cover[(e_mean > 1700) & (e_mean <= 2300)] = 2
    cover[e_mean > 2300] = 10
    cover[(e_max > 3300) & (e_mean > 2300)] = 11
    cover[(e_mean < 4) & (frac < .85) & (lat > 44.6) & (lon > 8)] = 8       # Po delta, Venetian lagoon
    cover[(e_mean < 4) & w_ & (((lon > 4.1) & (lon < 5) & (lat < 43.75) & (lat > 43.3)) | ((lon < -6) & (lat < 37.2) & (lat > 36.7)))] = 8   # Camargue, Donana
    cover[urban >= 2] = 9
    cover[kind <= 1] = 0
    relief[kind <= 1] = 0
    out = {"version": 2, "enc": "rle", "grid": {"r": r, "cols": FCOLS, "rows": FROWS, "orient": "pointy", "oddShift": True},
           "proj": {"lon0": LON0, "lat0": LAT0, "kx": KX, "ky": KY, "dx": DX, "dy": DY},
           "kind": rle(kind), "elev": rle(np.clip(np.where(kind == 0, np.round(e_mean / 50) * 50, e_mean), -4000, 4800)),
           "emax": rle(np.where(kind >= 2, np.clip(e_max, 0, 4810), 0)), "relief": rle(relief), "cover": rle(cover),
           "owner": rle(owner), "parent": rle(np.where(kind == 2, parent, -1))}
    jdump(out, os.path.join(DATA, "world_hd.json"))
    np.savez_compressed(os.path.join(BUILD, "hd.npz"), kind=kind, cover=cover, relief=relief)
    print("kinds", np.bincount(kind), "cover", np.bincount(cover[kind == 2], minlength=12))


if __name__ == "__main__":
    main()

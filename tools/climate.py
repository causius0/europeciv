#!/usr/bin/env python3
"""Climate normals 1970-2000: WorldClim v2.1, 10 arc-minutes, monthly means (cached in raw/shared/worldclim)."""
import functools, io, logging, os, zipfile

import numpy as np
import tifffile
from scipy import ndimage

from cfg import SHARED

logging.getLogger("tifffile").setLevel(logging.CRITICAL)            # WorldClim writes its nodata tag as text


@functools.lru_cache(None)
def _grid(var):
    """annual mean temperature / annual precipitation; sea filled from the nearest land pixel (coastal hexes)"""
    months = []
    with zipfile.ZipFile(os.path.join(SHARED, "worldclim", f"wc2.1_10m_{var}.zip")) as z:
        for n in sorted(f for f in z.namelist() if f.endswith(".tif")):
            months.append(tifffile.imread(io.BytesIO(z.read(n))).astype(np.float64)[180:360, 990:1230])   # 60..30N, 15W..25E
    a = np.stack(months)
    assert a.shape == (12, 180, 240), a.shape
    a[a < -1000] = np.nan
    a = a.mean(0) if var == "tavg" else a.sum(0)
    idx = ndimage.distance_transform_edt(np.isnan(a), return_distances=False, return_indices=True)
    return a[tuple(idx)]


def at(lon, lat):
    """-> mean temperature (C), precipitation (mm/year), bilinear"""
    row, col = (60 - np.asarray(lat)) * 6 - .5, (np.asarray(lon) + 15) * 6 - .5
    return tuple(ndimage.map_coordinates(_grid(v), [row, col], order=1, mode="nearest") for v in ("tavg", "prec"))


if __name__ == "__main__":
    for n, lo, la in (("Roma", 12.5, 41.9), ("Paris", 2.35, 48.86), ("Sevilla", -5.98, 37.39), ("Santiago", -8.55, 42.88)):
        print(n, *[round(float(v[0]), 1) for v in at([lo], [la])])

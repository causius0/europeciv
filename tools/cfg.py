#!/usr/bin/env python3
"""One place for everything the unified Italy + France + Spain map shares: projection, grids, countries, paths.

Projection: equirectangular km centred on the western Mediterranean; every tool and the browser use the same one
(world_hd.json "proj"). Two nested pointy-top lattices, both with odd rows shifted half a pitch to the right:
  statistics  R = 25 km    every number (one 25 km hex never mixes two countries)
  drawing     r = 25/3 km  what is painted; every third fine centre is a coarse centre
"""
import json, math, os, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RAW = os.path.join(ROOT, "raw")
SHARED = os.path.join(RAW, "shared")
BUILD = os.path.join(ROOT, "build")
DATA = os.path.join(ROOT, "site", "data")

LAT0, LON0 = 43.8, 4.5
KY = 111.194
KX = 111.32 * math.cos(math.radians(LAT0))
# map frame, km: Galicia..Salento and Dunkerque..Lampedusa/Melilla plus ~230 km of neighbours and sea
DX, DY = 1345.0, 1040.0
WIDTH, HEIGHT = 2705.0, 2230.0

R = 25.0
SUB = 3
r = R / SUB
FPW, FPH = math.sqrt(3) * r, 1.5 * r           # fine column / row pitch
CPW, CPH = math.sqrt(3) * R, 1.5 * R           # coarse
FCOLS, FROWS = int(math.ceil(WIDTH / FPW)) + 1, int(math.ceil(HEIGHT / FPH)) + 1
COLS, ROWS = int(math.ceil(WIDTH / CPW)) + 1, int(math.ceil(HEIGHT / CPH)) + 1
NCELLS = COLS * ROWS

COUNTRIES = {
    "IT": {
        "name": "Italy", "native": "Italia", "qid": "Q38", "langs": "it,en", "wiki": "it",
        "exclude": (), "bbox": (6.5, 35.2, 18.7, 47.2), "nuts3": 107, "nuts2": 21, "regions": 20,
        "city": "Province", "cities": "provinces", "metro": "Metropolitan city",
        "region": "Regione", "municipality": "comuni", "gadm": "ITA",
    },
    "FR": {
        "name": "France", "native": "France", "qid": "Q142", "langs": "fr,en", "wiki": "fr",
        "exclude": ("FRY", "FRZ"), "bbox": (-5.4, 41.2, 9.8, 51.3), "nuts3": 96, "nuts2": 22, "regions": 13,
        "city": "Département", "cities": "départements", "metro": "Métropole",
        "region": "Région", "municipality": "communes", "gadm": "FRA",
    },
    "ES": {
        "name": "Spain", "native": "España", "qid": "Q29", "langs": "es,ca,gl,eu,en", "wiki": "es",
        "exclude": ("ES7", "ESZ"), "bbox": (-9.8, 35.1, 4.6, 44.0), "nuts3": 52, "nuts2": 18, "regions": 18,
        "city": "Province", "cities": "provinces", "metro": "Metropolitan province",
        "region": "Comunidad autónoma", "municipality": "municipios", "gadm": "ESP",
    },
}
ORDER = ("IT", "FR", "ES")
UA = "europeciv/1.0 (open-data strategy map; static site)"


def to_km(lon, lat):
    return (lon - LON0) * KX + DX, (LAT0 - lat) * KY + DY


def to_lonlat(x, y):
    return (x - DX) / KX + LON0, LAT0 - (y - DY) / KY


def centre(idx, cols=COLS, pw=CPW, ph=CPH):
    row, col = divmod(int(idx), cols)
    return col * pw + (pw / 2 if row % 2 else 0.0), row * ph


def nearest_cell(x, y, cols=COLS, rows=ROWS, pw=CPW, ph=CPH):
    """hexagonal lattices: the containing hex is the one with the nearest centre"""
    best, bd = -1, float("inf")
    r0 = int(y // ph)
    for row in (r0 - 1, r0, r0 + 1, r0 + 2):
        if not 0 <= row < rows:
            continue
        off = pw / 2 if row % 2 else 0.0
        c0 = int((x - off) // pw)
        for col in (c0, c0 + 1):
            if not 0 <= col < cols:
                continue
            d = (col * pw + off - x) ** 2 + (row * ph - y) ** 2
            if d < bd:
                bd, best = d, row * cols + col
    return best


def neighbours(idx, cols=COLS, rows=ROWS):
    row, col = divmod(int(idx), cols)
    s = 0 if row % 2 else -1
    for a, b in ((row, col + 1), (row, col - 1), (row - 1, col + s), (row - 1, col + s + 1),
                 (row + 1, col + s), (row + 1, col + s + 1)):
        if 0 <= a < rows and 0 <= b < cols:
            yield a * cols + b


def excluded(nuts, iso):
    return any(nuts.startswith(p) for p in COUNTRIES[iso]["exclude"])


def jload(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _plain(v):
    """numpy scalars -> python"""
    if hasattr(v, "item"):
        return v.item()
    raise TypeError(type(v))


def jdump(obj, path, **kw):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    kw.setdefault("separators", (",", ":"))
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, allow_nan=False, default=_plain, **kw)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)
    print(f"wrote {os.path.relpath(path, ROOT)}: {os.path.getsize(path):,} B")


# ---- shims for the country-config API used by the fetchers
def atomic_write_json(path, obj, compact=True):
    kw = {"separators": (",", ":")} if compact else {"indent": 1}
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, **kw)
    os.replace(tmp, path)
    return os.path.getsize(path)

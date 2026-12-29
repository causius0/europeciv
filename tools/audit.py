#!/usr/bin/env python3
"""Independent audit of the published files (site/data). Exit code 1 if anything fails.

With --published it needs no downloads: checks against Eurostat tables and GISCO outlines are skipped (this is what CI runs).

Reads what the site serves and checks it against the original downloads (Eurostat slices, GISCO outlines), not against the build's
own intermediate files.
"""
import csv, json, math, os, re, sys, zipfile
from collections import Counter, defaultdict

import numpy as np
import shapefile
from PIL import Image, ImageDraw
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA, RAW = os.path.join(ROOT, "site", "data"), os.path.join(ROOT, "raw")
load = lambda n: json.load(open(os.path.join(DATA, n + ".json"), encoding="utf-8"))
bad = []
FULL = "--published" not in sys.argv


def check(ok, what, detail=""):
    print(("ok    " if ok else "FAIL  ") + what + (f"  {detail}" if detail != "" else ""))
    if not ok:
        bad.append(what)


def unrle(a):
    return np.repeat(np.array(a[::2]), np.array(a[1::2]))


def eurostat(iso, pid, **want):
    out = defaultdict(dict)
    for r in csv.DictReader(open(os.path.join(RAW, iso.lower(), "eurostat_" + pid, "slice.csv"), encoding="utf-8")):
        if r["value"] and all(r.get(k) == v for k, v in want.items()):
            out[r["geo"]][r["time"]] = float(r["value"])
    return out


world, cities, nation, lenses, hd, res, core, lm = map(load, ("world", "cities", "nation", "lenses", "world_hd", "resources", "resources-core", "landmarks"))
hd = {k: unrle(v) if isinstance(v, list) else v for k, v in hd.items()}
owner, counties = np.array(world["owner"]), world["counties"]
EXCL = {"IT": (), "FR": ("FRY",), "ES": ("ES70",)}
WANT = {"IT": (107, 20), "FR": (96, 13), "ES": (52, 18)}
by = {i: [c for c in cities if c["country"] == i] for i in WANT}

print("== territory")
for iso, (n, r) in WANT.items():
    check(len(by[iso]) == n and len({c["region"] for c in by[iso]}) == r, f"{iso}: {n} cities, {r} regions", f"{len(by[iso])}, {len({c['region'] for c in by[iso]})}")
check(not [c["id"] for c in cities if c["id"].startswith(("FRY", "ES70"))], "no overseas department or Canary province")
check({"ES630", "ES640", "ES531", "ES532", "ES533", "FRM01", "FRM02"} <= {c["id"] for c in cities}, "Ceuta, Melilla, Balearics and Corsica present")
names = Counter(c["region"] for c in cities)
check(len({r["name"] for r in nation["regions"]}) == 51 == len(names), "51 regions, unique names")

print("== capitals and hexes")
cells = [c["cell"] for c in cities]
check(min(cells) >= 0, "no city without a hex", sum(c < 0 for c in cells))
check(len(set(cells)) == 255, "no two cities in one hex", 255 - len(set(cells)))
code = [c["code"] for c in counties]
check(all(code[owner[c["cell"]]] == c["id"] for c in cities), "255 of 255 cities own their capital's hex", sum(code[owner[c["cell"]]] == c["id"] for c in cities))
check(all(hd["kind"][c["fine"]] == 2 and code[hd["owner"][c["fine"]]] == c["id"] for c in cities), "... and their capital's drawn hex")
have, drawn = Counter(owner[owner >= 0].tolist()), Counter(hd["owner"][hd["kind"] == 2].tolist())
check(len(have) == 255 and len(drawn) == 255, "no province without hexes", f"smallest {min(have.values())} data, {min(drawn.values())} drawn")
P = hd["proj"]
km = lambda lon, lat: ((np.asarray(lon) - P["lon0"]) * P["kx"] + P["dx"], (P["lat0"] - np.asarray(lat)) * P["ky"] + P["dy"])
R, cols = world["grid"]["radius"], world["grid"]["cols"]
off = []
for c in cities:
    x, y = km(c["cap_lon"], c["cap_lat"])
    row, col = divmod(c["cell"], cols)
    off.append((math.hypot((col + (row % 2) / 2) * math.sqrt(3) * R - x, row * 1.5 * R - y), c["name"]))
check(max(off)[0] < 80, "capital hexes near their town", f"farthest {max(off)[1]} {max(off)[0]:.0f} km; {sum(d > 30 for d, _ in off)} beyond 30 km")
land = hd["kind"] == 2
check(all(hd["owner"][i] == owner[hd["parent"][i]] for i in np.nonzero(land)[0]), "every drawn hex shows numbers of its own province")
check(np.array_equal(np.unique(hd["parent"][land]), np.nonzero(owner >= 0)[0]), "every data hex is drawn somewhere")

print("== population and GDP against Eurostat")
for iso in WANT if FULL else ():
    ok = lambda g, n: len(g) == n and not g.startswith(EXCL[iso] or ("-",)) and not g.endswith("Z") and g.startswith({"IT": "IT", "FR": "FR", "ES": "ES"}[iso])
    p3 = eurostat(iso, "demo_r_pjangrp3", age="TOTAL", sex="T")
    ref = {g: s[max(s)] for g, s in p3.items() if ok(g, 5)}
    mine = {c["id"]: c["population"] for c in by[iso]}
    a, b = sum(mine.values()), sum(ref[g] for g in mine)
    check(abs(a / b - 1) < .01, f"{iso} population {a:,}", f"Eurostat {b:,.0f} ({(a / b - 1) * 100:+.2f}%)")
    w = max((abs(mine[g] / ref[g] - 1), g) for g in mine)
    check(w[0] < .03, f"{iso} every province within 3%", f"worst {w[1]} {w[0] * 100:.2f}%")
    g2 = eurostat(iso, "nama_10r_2gdp", unit="MIO_EUR")
    yr = by[iso][0]["gdp_year"]
    a, b = sum(c["gdp"] for c in by[iso]) / 1e6, sum(s[yr] for g, s in g2.items() if ok(g, 4) and yr in s)
    check(abs(a / b - 1) < .01, f"{iso} GDP {yr} {a:,.0f} million", f"Eurostat {b:,.0f}")
    for label, field, tol, tab in (("unemployment", "unemployment", .1, eurostat(iso, "lfst_r_lfu3rt", isced11="TOTAL")), ("life expectancy", "life_expect", .01, eurostat(iso, "demo_r_mlifexp", age="Y_LT1", unit="YR")),
                                   ("hospital beds", "hospital_beds_pc", .06, eurostat(iso, "tgs00064"))):
        ref = tab.get(iso) or {"": sum(s[max(s)] * sum(c["population"] for c in by[iso] if c["nuts2"] == g) for g, s in tab.items() if ok(g, 4)) / sum(mine.values())}
        v = sum(c[field] * c["population"] for c in by[iso]) / sum(mine.values())
        check(abs(v / ref[max(ref)] - 1) < tol, f"{iso} {label} {v:.2f}", f"Eurostat national {ref[max(ref)]:.2f}" if iso in tab else f"regions {ref['']:.2f}")
for iso in WANT:
    hexpop = sum(world["cellPop"][i] for i in np.nonzero(owner >= 0)[0] if counties[owner[i]]["country"] == iso)
    check(hexpop == sum(c["population"] for c in by[iso]) == nation["countries"][iso]["population"], f"{iso} hexes, provinces and nation agree", hexpop)
for k in ("population", "gdp", "births", "deaths", "foreign", "employed"):
    check(abs(sum(nation["countries"][i][k] for i in WANT) / nation["nation"][k] - 1) < 1e-6 and abs(sum(c[k] for c in cities) / nation["nation"][k] - 1) < 1e-6, f"cities, countries and total agree on {k}")

print("== lenses")
RANGE = {"density": (0.5, 25000), "age": (33, 60), "foreign": (0, 40), "nat_growth": (-20, 12), "unemployment": (1.5, 32), "gdp_pc": (15000, 140000),
         "income": (12000, 42000), "built": (0, 60), "elevation": (0, 3200), "relief": (0, 1000), "quakes": (0, 12), "tourism": (0.2, 90), "beds": (10, 90),
         "life_expect": (79, 87), "researchers": (0.5, 30), "students": (2, 330), "vehicles": (0.2, 2.2), "industry": (0, 45), "internet": (80, 100),
         "climate": (-5, 21), "rain": (180, 2600), "heritage": (0, 400), "attention": (100, 5e6), "photos": (50, 3e6), "biodiversity": (1, 1e5)}
iso_of = np.array([c["country"] for c in counties])[owner[np.array(lenses["cells"])]]
check(len(lenses["lenses"]) == 25 and lenses["cells"] == np.nonzero(owner >= 0)[0].tolist(), "25 lenses over every land hex")
for l in lenses["lenses"]:
    v = np.array([np.nan if x is None else x for x in l["values"]], float)
    cover = {i: float(np.mean(~np.isnan(v[iso_of == i]))) for i in WANT}
    lo, hi = np.nanmin(v), np.nanmax(v)
    check(min(cover.values()) >= .99 and RANGE[l["id"]][0] <= lo and hi <= RANGE[l["id"]][1], f"{l['id']:13s} {lo:>10,.1f} .. {hi:>11,.1f}",
          " ".join(f"{i} {np.nanmedian(v[iso_of == i]):,.1f}" for i in WANT) + ("" if min(cover.values()) == 1 else f"  coverage {cover}"))
w = np.array(world["cellPop"])[np.array(lenses["cells"])]
L = {l["id"]: np.array([np.nan if x is None else x for x in l["values"]], float) for l in lenses["lenses"]}
for lid, f in (("gdp_pc", "gdp_pc"), ("unemployment", "unemployment"), ("life_expect", "life_expect")):
    for iso in WANT:
        m = iso_of == iso
        a, b = np.average(L[lid][m], weights=w[m]), sum(c[f] * c["population"] for c in by[iso]) / sum(c["population"] for c in by[iso])
        check(abs(a / b - 1) < .005, f"{lid} {iso}: hexes average to the cities' rate, weighted by people", f"{a:,.2f} / {b:,.2f}")

check(all(len(set(l["values"])) > 5 and sum(v is None for v in l["values"]) < .1 * len(l["values"]) for l in lenses["lenses"]), "no lens is flat or more than a tenth empty")
check(max(L["biodiversity"]) < 1e5, "biodiversity is per km2, not a national total")
check(len({c["gdp_pc"] for c in cities}) > .9 * len(cities), "GDP per person is provincial, not a regional average")
pax = {i: sum(c["air_pax"] or 0 for c in by[i]) for i in WANT}
check(all(5e7 < v < 5e8 for v in pax.values()), "air passengers are counted in people, not thousands", {i: f"{v / 1e6:.0f} M" for i, v in pax.items()})
check(all((w == 0) == (o >= 0) and (w == 4) == (o == -3) for w, o in zip(world["water"], world["owner"])), "only the three countries' hexes are marked as our land")

print("== places")
lon, lat = np.array(res["lon"]) / 1e4, np.array(res["lat"]) / 1e4
prov, cell = unrle(res["p"]), unrle(res["cell"])
typ = np.repeat([t for t, _ in res["runs"]], [n for _, n in res["runs"]])
piso = np.array([c["country"] for c in counties])[prov]
check(len(typ) == len(lon) == len(prov) == len(cell) == len(res["name"]), f"{len(typ):,} places in {len(res['types'])} types", dict(Counter(piso.tolist())))
check(set(typ) == {t["id"] for t in res["types"]}, "every type has places and a name")
check(bool((owner[cell] == prov).all()), "every place belongs to a hex of its own province")
x, y = km(lon, lat)
check(bool(((x > 0) & (x < world["width"]) & (y > 0) & (y < world["height"])).all()), "every place inside the map")
check(not ((lat < 30) | (lon < -10) | (lon > 19)).any(), "no overseas or Canary place moved to a border")
if FULL:
    # countries from the GISCO outlines, at 0.5 km
    W, H = int(world["width"] * 2), int(world["height"] * 2)
    img = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(img)
    z = zipfile.ZipFile(os.path.join(RAW, "shared", "gisco", "CNTR_RG_03M_2024_4326.shp.zip"))
    base = [n for n in z.namelist() if n.endswith(".shp")][0][:-4]
    rd = shapefile.Reader(**{k: z.open(f"{base}.{k}") for k in ("shp", "dbf", "shx")})
    IDS = {"IT": 1, "FR": 2, "ES": 3}
    for sr in rd.iterShapeRecords():
        b = sr.shape.bbox
        if b[2] < -13 or b[0] > 22 or b[3] < 33 or b[1] > 54:
            continue
        ends = list(sr.shape.parts) + [len(sr.shape.points)]
        for s, e in zip(ends[:-1], ends[1:]):
            p = np.array(sr.shape.points[s:e])
            X, Y = km(p[:, 0], p[:, 1])
            a = float(np.sum(X[:-1] * Y[1:] - X[1:] * Y[:-1]))
            if a > 0:                                          # outer ring (clockwise in lon/lat)
                d.polygon(list(zip(X * 2, Y * 2)), fill=IDS.get(sr.record["CNTR_ID"], 9))
    for sr in rd.iterShapeRecords():                           # San Marino and the Vatican lie in holes of Italy
        if sr.record["CNTR_ID"] in ("SM", "VA", "AD", "MC"):
            X, Y = km(*np.array(sr.shape.points).T)
            d.polygon(list(zip(X * 2, Y * 2)), fill=9)
    C = np.array(img)
    at = C[(y * 2).astype(int), (x * 2).astype(int)]
    mine = np.array([IDS[i] for i in piso])
    tol = {i: ndimage.distance_transform_edt(C != i)[(y * 2).astype(int), (x * 2).astype(int)] / 2 for i in (1, 2, 3)}
    dist = np.choose(mine - 1, [tol[1], tol[2], tol[3]])
    wrong = (at != 0) & (at != mine) & (dist > 2)
    check(int(wrong.sum()) == 0, "no place on a neighbour's land (2 km tolerance for the outline)", [(res["name"][i], typ[i]) for i in np.nonzero(wrong)[0][:8]] or 0)
    sea = (at == 0) & (dist > 3)
    print("      offshore by more than 3 km:", int(sea.sum()), dict(Counter(typ[sea].tolist())))
    check(set(typ[sea]) <= {"island", "lighthouse", "port", "wind", "marine", "cape", "volcano", "lng", "wonder", "beach", "archaeology"}, "only sea things, and Roman wrecks, stand out at sea", sorted(set(typ[sea])))
sites = {i: len({n for n, t, q in zip(res["name"], typ, piso) if t == "wonder" and q == i}) for i in WANT}
check(sites["IT"] == 62 and sites["FR"] >= 46 and sites["ES"] >= 45, "UNESCO inscriptions", sites)
story = {res["lm"][k + 1] for k in range(0, len(res["lm"]), 2)}
check(story <= set(lm["landmarks"]), "every story link opens a story", f"{len(story)} stories, {len(res['lm']) // 2} markers")
check(all(v.get("summary") and v.get("url") for v in lm["landmarks"].values()), "every story has text and a source")
check(core["partial"] and not res["partial"] and set(core["name"]) <= set(res["name"]), "core file is a subset", len(core["name"]))
val = {res["value"][k]: res["value"][k + 1] for k in range(0, len(res["value"]), 2)}
CAP = {"stadium": 110, "university": 300, "nuclear": 6000, "hydro": 3000, "wind": 2000, "airport": 80, "lighthouse": 220, "mountain": 4810, "hospital": 6000, "power": 6000, "volcano": 3500}
volc = {n for n, t, i in zip(res["name"], typ, piso) if t == "volcano" and i == "IT"}
check({"Etna", "Vesuvio", "Stromboli", "Vulcano"} <= volc, "Italy's volcanoes", len(volc))
big = [(res["name"][i], v) for i, v in val.items() if v > CAP.get(typ[i], 1e9)]
check(not big, "sizes are plausible", big[:6] or "")
check(not [n for n in res["name"] if re.search(r"<[a-z/]|^Q\d+$", n)], "no markup or bare ids in names")

print("== rivers, lakes, sources, size")
check({"Po", "Loire", "Ebro", "Garonne", "Tevere"} <= {r["name"] for r in world["rivers"]}, f"{len(world['rivers'])} rivers")
if FULL:
    near = ndimage.distance_transform_edt(~np.isin(C, (1, 2, 3))) / 2
    far = [l["name"] or "?" for l in world["lakes"] if min(near[min(H - 1, max(0, int(r[k + 1] * 2))), min(W - 1, max(0, int(r[k] * 2)))] for r in l["rings"] for k in range(0, len(r), 2)) > 2]
    check(not far, f"{len(world['lakes'])} lakes, none wholly abroad", far or "")
src, idx = load("sources"), load("sources-index")
ids = [s["id"] for s in src]
check(len(ids) == len(set(ids)) == idx["count"], f"{len(ids)} datasets, unique")
check(all(s["files"] and all(f["url"].startswith("https://") and f["sha256"] for f in s["files"]) for s in src), "every file has an address and a checksum")
files = Counter(f["file"] for s in src for f in s["files"] if not f["file"].startswith("build/"))
check(max(files.values()) == 1, "no file is listed under two datasets")
check(not [s["id"] for s in src if not all(s.get(k) for k in ("title", "publisher", "license"))], "every dataset has title, publisher and licence")
check(not {l["source"] for l in lenses["lenses"]} - set(ids) and not {t["source"] for t in res["types"]} - set(ids), "every lens and category names a listed dataset",
      {l["source"] for l in lenses["lenses"]} - set(ids) or "")
size = {f[:-5]: os.path.getsize(os.path.join(DATA, f)) for f in os.listdir(DATA)}
first = sum(size[k] for k in ("world", "cities", "nation", "lenses", "world_hd", "resources-core", "sources-index"))
check(first < 2e6, f"first paint needs {first / 1e6:.2f} MB of data (uncompressed)", f"full places file {size['resources'] / 1e6:.1f} MB")

print(f"\n{len(bad)} failed" + ("".join("\n  - " + b for b in bad) if bad else ": the audit passes"))
sys.exit(1 if bad else 0)

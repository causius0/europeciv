#!/usr/bin/env python3
"""Unified geography -> build/geo_base.json + build/lattice.npz

  * municipalities: ISTAT 2024 limits for Italy (adapters/it_istat.py), GISCO LAU 2021 for France and Spain
  * provinces/departements: GISCO NUTS 3 polygons (255), regions: ISTAT regioni / regions (NUTS 1) / comunidades (NUTS 2)
  * drawing lattice: every fine hex takes the land, country and province covering most of its area (0.5 km raster of
    the GISCO polygons), so borders and coasts follow the real ones and neighbours are never mistaken for sea
  * capitals: 255 capitals get 255 different fine hexes and 255 different 25 km hexes (minimum-distance assignment);
    each province owns its capital's hex
  * statistics hexes: one owner, one country. A fine hex shows the 25 km hex of its own province, a municipality is
    counted in the 25 km hex shown at its own position, so no number leaks over a border, national or provincial
"""
import io, math, os, zipfile
from collections import Counter, defaultdict

import numpy as np
import shapefile
from PIL import Image, ImageDraw
from scipy import ndimage
from scipy.optimize import linear_sum_assignment
from scipy.spatial import cKDTree

import cfg
from cfg import (BUILD, COLS, COUNTRIES, CPH, CPW, FCOLS, FPH, FPW, FROWS, HEIGHT, NCELLS, ORDER, RAW, ROWS, SHARED,
                 WIDTH, excluded, jdump, jload, to_km)
from capitals import CAPITALS, coordinates

PX = 0.5                                   # km per raster pixel
RW, RH = int(WIDTH / PX), int(HEIGHT / PX)
GISCO = os.path.join(SHARED, "gisco")
REGION_NAMES = {"FRB": "Centre-Val de Loire", "FR1": "Île-de-France", "FRL": "Provence-Alpes-Côte d'Azur",
                "FRM": "Corse", "ES12": "Asturias", "ES30": "Madrid", "ES52": "Comunitat Valenciana",
                "ES53": "Illes Balears", "ES62": "Murcia", "ES63": "Ceuta", "ES64": "Melilla"}
CITY_NAMES = {"ES111": "A Coruña", "ES531": "Ibiza & Formentera", "ES521": "Alicante", "ES522": "Castellón",
              "ES523": "Valencia", "ES211": "Álava"}
METRO = {"FR101", "FRK26", "FRL04", "FRE11", "FRJ23", "FRI12", "FRL03", "FRG01", "FRF11", "FRJ13", "FRK24", "FRD22",
         "FRH03", "FRL05", "ES300", "ES511", "ES523", "ES618", "ES617", "ES213", "ES243", "ES521", "ES620"}


def rings_km(shape):
    parts = list(shape.parts) + [len(shape.points)]
    pts = np.asarray(shape.points, dtype=float)[:, :2]
    x, y = to_km(pts[:, 0], pts[:, 1])
    return [np.column_stack([x[a:b], y[a:b]]) for a, b in zip(parts, parts[1:]) if b - a > 2]


def signed(r):
    x, y = r[:, 0], r[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def paint(img, rings, value):
    """outer rings then holes (GISCO: holes run the other way round)"""
    d = ImageDraw.Draw(img)
    big = max(rings, key=lambda r: abs(signed(r)))
    sgn = signed(big) > 0
    holes = []
    for r in rings:
        p = [tuple(q) for q in (r / PX).tolist()]
        if (signed(r) > 0) == sgn:
            d.polygon(p, fill=value)
        else:
            holes.append(p)
    return holes


def rasters():
    """nut: index+1 into the NUTS3 list; foreign: 1 where another country's land is"""
    nr = shapefile.Reader(os.path.join(GISCO, "nuts_2021", "NUTS_RG_03M_2021_4326.shp"))
    n3, names = [], {}
    for s in nr.iterShapeRecords():
        rec = s.record.as_dict()
        iso, nid = rec["CNTR_CODE"], rec["NUTS_ID"]
        if iso not in COUNTRIES or excluded(nid, iso):
            continue
        names[nid] = rec["NAME_LATN"].replace("’", "'").replace(" — ", "-")
        if rec["LEVL_CODE"] == 3:
            n3.append((nid, iso, rings_km(s.shape)))
    n3.sort(key=lambda t: (ORDER.index(t[1]), t[0]))
    fr = Image.new("L", (RW, RH), 0)
    cr = shapefile.Reader(os.path.join(GISCO, "cntr_2024", "CNTR_RG_03M_2024_4326.shp"))
    for s in cr.iterShapeRecords():
        cid = s.record["CNTR_ID"]
        x0, y0, x1, y1 = s.shape.bbox
        if cid in COUNTRIES or x1 < -13 or x0 > 22.5 or y1 < 33 or y0 > 54:
            continue
        paint(fr, rings_km(s.shape), 1)
    im = Image.new("I", (RW, RH), 0)
    # largest first, so enclaves are repainted by their own polygon
    for k in sorted(range(len(n3)), key=lambda k: -sum(abs(signed(r)) for r in n3[k][2])):
        paint(im, n3[k][2], k + 1)
    nut = np.asarray(im, dtype=np.int32)
    foreign = np.asarray(fr, dtype=bool) & (nut == 0)
    return n3, names, nut, foreign


def natural_earth(name):
    """[(attributes, rings in km)] of a cached Natural Earth 10m polygon layer, map frame only"""
    z = zipfile.ZipFile(os.path.join(SHARED, "natural_earth", name + ".zip"))
    base = [f for f in z.namelist() if f.endswith(".shp")][0][:-4]
    rd = shapefile.Reader(**{k: io.BytesIO(z.read(f"{base}.{k}")) for k in ("shp", "dbf", "shx")})
    for sr in rd.iterShapeRecords():
        x0, y0, x1, y1 = sr.shape.bbox
        if x1 > -12 and x0 < 21.5 and y1 > 33.5 and y0 < 53:
            yield sr.record.as_dict(), rings_km(sr.shape)


def layer(shapes):
    im = Image.new("L", (RW, RH), 0)
    for rings in shapes:
        for hole in paint(im, rings, 1):
            ImageDraw.Draw(im).polygon(hole, fill=0)
    return np.asarray(im, dtype=bool)


def our_lakes(nut):
    """lakes that touch Italy, France or Spain (Geneva, Maggiore, Lugano...), none that lie wholly abroad"""
    out, seen = [], []
    ours = ndimage.binary_dilation(nut > 0, iterations=2)
    for name in ("ne_10m_lakes", "ne_10m_lakes_europe"):
        for rec, rings in natural_earth(name):
            b = np.concatenate([rings[0].min(0), rings[0].max(0)])
            if any(np.abs(b - s).max() < 6 for s in seen) or abs(signed(rings[0])) < 4:
                continue                                   # the Europe file repeats lakes of the world file
            m = layer([rings])
            if (m & ours).any():
                seen.append(b)
                out.append((rec.get("name") or rec.get("name_en") or "", rings))
    return out


def lau_centroids():
    cache = os.path.join(BUILD, "lau_2021.json")
    if os.path.exists(cache):
        return jload(cache)
    out = []
    rd = shapefile.Reader(os.path.join(GISCO, "lau_2021", "LAU_RG_01M_2021_4326.shp"))
    for i, rec in enumerate(rd.iterRecords()):
        iso = rec["CNTR_CODE"]
        if iso not in ("FR", "ES"):
            continue
        rings = rings_km(rd.shape(i))
        big = max(rings, key=lambda r: abs(signed(r)))
        a = signed(big)
        x, y = big[:, 0], big[:, 1]
        x2, y2 = np.roll(x, -1), np.roll(y, -1)
        cr = x * y2 - x2 * y
        out.append([iso, rec["LAU_ID"], rec["LAU_NAME"], int(max(rec["POP_2021"] or 0, 0)),
                    round(float(rec["AREA_KM2"] or 0), 2),
                    round(float(((x + x2) * cr).sum() / (6 * a)), 2), round(float(((y + y2) * cr).sum() / (6 * a)), 2)])
    jdump(out, cache)
    return out


def main():
    n3, names, nut, foreign = rasters()
    ids = [t[0] for t in n3]
    cty = [t[1] for t in n3]
    print("NUTS 3:", Counter(cty))
    index = {k: i for i, k in enumerate(ids)}

    # ------------------------------------------------ municipalities
    from adapters import it_istat
    it = it_istat.build_geo_base({"raw_country": os.path.join(RAW, "it"), "raw": RAW})
    it_prov = {p["code"]: p for p in it["provincie"]}
    muni = [{"id": c["pro_com"], "c": "IT", "name": c["name"], "prov": index[it_prov[c["prov_code"]]["nuts3"]],
             "x": c["x"], "y": c["y"], "area": c["area_km2"]} for c in it["comuni"]]
    votes, tmp = defaultdict(Counter), []
    dist, near = ndimage.distance_transform_edt(nut == 0, return_indices=True)
    for iso, lau, name, pop, area, x, y in lau_centroids():
        if not (0 <= x < WIDTH and 0 <= y < HEIGHT):
            continue                                       # overseas departements, Canary Islands
        px, py = int(x / PX), int(y / PX)
        d = dist[py, px] * PX
        k = nut[near[0][py, px], near[1][py, px]] - 1
        if d > 25 or cty[k] != iso:
            k = -1
        else:
            votes[iso, lau[:2]][k] += 1
        tmp.append((iso, lau, name, pop, area, x, y, k))
    drop = 0
    for iso, lau, name, pop, area, x, y, k in tmp:
        if (iso, lau[:2]) != ("ES", "07"):                 # Balearic province = 3 NUTS 3 islands: keep the position
            v = votes.get((iso, lau[:2]))
            if not v:
                drop += 1
                continue
            k = v.most_common(1)[0][0]
        if k < 0:
            drop += 1
            continue
        muni.append({"id": lau, "c": iso, "name": name.split("/")[0] if iso == "ES" else name, "prov": k,
                     "x": x, "y": y, "area": area, "pop21": pop})
    print("municipalities:", Counter(m["c"] for m in muni), "outside the map:", drop)

    # ------------------------------------------------ provinces, regions
    dep = {v.most_common(1)[0][0]: key[1] for key, v in votes.items() if key[0] == "FR"}
    sig_es = dict(zip("ES111 ES112 ES113 ES114 ES120 ES130 ES211 ES212 ES213 ES220 ES230 ES241 ES242 ES243 ES300 ES411 "
                      "ES412 ES413 ES414 ES415 ES416 ES417 ES418 ES419 ES421 ES422 ES423 ES424 ES425 ES431 ES432 ES511 "
                      "ES512 ES513 ES514 ES521 ES522 ES523 ES531 ES532 ES533 ES611 ES612 ES613 ES614 ES615 ES616 ES617 "
                      "ES618 ES620 ES630 ES640".split(),
                      "C LU OR PO O S VI SS BI NA LO HU TE Z M AV BU LE P SA SG SO VA ZA AB CR CU GU TO BA CC B GI L T A "
                      "CS V IB PM ME AL CA CO GR H J MA SE MU CE ML".split()))
    it_by_n3 = {p["nuts3"]: p for p in it["provincie"]}
    provs = []
    for i, nid in enumerate(ids):
        iso = cty[i]
        meta = COUNTRIES[iso]
        if iso == "IT":
            p = it_by_n3[nid]
            reg, name, sigla = "IT-" + p["reg"], p["name"], p["sigla"]
            tipo, metro = p["tipo"], p["metropoli"]
        else:
            reg = nid[:3] if iso == "FR" else nid[:4]
            name = CITY_NAMES.get(nid, names[nid])
            sigla = dep[i] if iso == "FR" else sig_es[nid]
            metro = nid in METRO
            tipo = meta["metro"] if metro and iso == "ES" else meta["city"]
            if nid in ("ES630", "ES640"):
                tipo = "Autonomous city"
            elif nid.startswith("ES53"):
                tipo = "Island territory"
        provs.append({"code": nid, "country": iso, "name": name, "sigla": sigla, "nuts3": nid, "nuts2": nid[:4],
                      "reg": reg, "tipo": tipo, "metro": bool(metro)})
    regions = {}
    for r in it["regioni"]:
        regions["IT-" + r["code"]] = {"code": "IT-" + r["code"], "country": "IT", "name": r["name"], "group": r["ripartizione"]}
    for p in provs:
        if p["reg"] not in regions:
            regions[p["reg"]] = {"code": p["reg"], "country": p["country"],
                                 "name": REGION_NAMES.get(p["reg"], names[p["reg"]]),
                                 "group": names.get(p["reg"][:3], "") if p["country"] == "ES" else ""}
    print("regions:", Counter(r["country"] for r in regions.values()))

    # ------------------------------------------------ capitals
    xy = coordinates(provs, muni)
    cap = np.array([to_km(*xy[p["code"]][1:3]) for p in provs])

    # ------------------------------------------------ fine lattice
    N = FCOLS * FROWS
    fi = np.arange(N)
    frow, fcol = fi // FCOLS, fi % FCOLS
    fx = fcol * FPW + np.where(frow % 2 == 1, FPW / 2, 0.0)
    fy = frow * FPH
    ftree = cKDTree(np.column_stack([fx, fy]))
    lakes = our_lakes(nut)
    lk = layer([r for _, r in lakes])
    urb = layer([r for _, r in natural_earth("ne_10m_urban_areas")])
    at = lambda a, x, y: a[np.clip((y / PX).astype(int), 0, RH - 1), np.clip((x / PX).astype(int), 0, RW - 1)]
    lake = at(lk, fx, fy)
    ring = [(0, 0)] + [(0.45 * cfg.r * math.cos(math.pi * (k + .5) / 3), 0.45 * cfg.r * math.sin(math.pi * (k + .5) / 3)) for k in range(6)]
    urban = sum(at(urb, fx + a, fy + b).astype(int) for a, b in ring)
    yy, xx = np.mgrid[0:RH, 0:RW]
    _, cell = ftree.query(np.column_stack([(xx.ravel() + .5) * PX, (yy.ravel() + .5) * PX]), workers=-1)
    cell = cell.astype(np.int64)
    npx = np.bincount(cell, minlength=N)
    npx_full = math.sqrt(3) * 1.5 * cfg.r ** 2 / PX ** 2
    np.maximum(npx, 1, out=npx)
    fl = nut.ravel()
    P = len(ids)
    cover = np.bincount(cell * (P + 1) + fl, minlength=N * (P + 1)).reshape(N, P + 1)
    own_px = cover[:, 1:]
    tgt = own_px.sum(1)
    forpx = np.bincount(cell, weights=foreign.ravel(), minlength=N)
    owner = np.where((tgt + forpx) / npx_full >= 0.5, np.where(tgt >= forpx, own_px.argmax(1), -3), -1)
    lake &= owner != -1
    owner[lake] = -1
    # small islands that never fill half a hex still get their best one (Ustica, Ouessant, Formentera's islets...)
    lab, k = ndimage.label(nut > 0, structure=np.ones((3, 3)))
    covered = np.zeros(k + 1, bool)
    lf = lab.ravel()
    covered[np.unique(lf[owner[cell] >= 0])] = True
    size = np.bincount(lf, minlength=k + 1) * PX * PX
    islets = []
    for j in np.nonzero(~covered & (size >= 9))[0]:
        if j == 0:
            continue
        c = Counter(cell[lf == j].tolist()).most_common(1)[0][0]
        if owner[c] == -1 and not lake[c]:
            owner[c] = own_px[c].argmax()
            islets.append(int(c))
    print(f"fine lattice {FCOLS}x{FROWS}: target land {(owner >= 0).sum():,}, foreign {(owner == -3).sum():,}, islets {len(islets)}")

    def assign(tree, n_near, majority, dist_unit, forbid):
        """one different hex per capital, as near as possible, preferably already the province's own"""
        d, c = tree.query(cap, k=n_near)
        cells = np.unique(c)
        pos = {int(v): i for i, v in enumerate(cells)}
        cost = np.full((P, len(cells)), 1e6)
        for i in range(P):
            for dd, cc in zip(d[i], c[i]):
                m = majority[cc]
                pen = 0 if m == i else (0.35 if m >= 0 and cty[m] == cty[i] else 1.0 if m == -1 else 30)
                cost[i, pos[int(cc)]] = (dd / dist_unit) ** 2 + pen
        a, b = linear_sum_assignment(cost)
        assert (cost[a, b] < 1e5).all()
        return cells[b[np.argsort(a)]], np.array([d[i][list(c[i]).index(cells[b[i]])] for i in range(P)])

    fcap, fdist = assign(ftree, 19, owner, FPW, None)
    owner[fcap] = np.arange(P)
    lake[fcap] = False
    print("capital -> fine hex km: median %.1f max %.1f (%s)" % (np.median(fdist), fdist.max(), provs[int(fdist.argmax())]["name"]))

    # ------------------------------------------------ statistics hexes
    ci = np.arange(NCELLS)
    gx = (ci % COLS) * CPW + np.where((ci // COLS) % 2 == 1, CPW / 2, 0.0)
    gy = (ci // COLS) * CPH
    ctree = cKDTree(np.column_stack([gx, gy]))
    _, geo_parent = ctree.query(np.column_stack([fx, fy]))
    tally = np.zeros((NCELLS, P))
    land = owner >= 0
    np.add.at(tally, (geo_parent[land], owner[land]), 1)
    fgn = np.bincount(geo_parent[owner == -3], minlength=NCELLS)
    lakes_sea = np.bincount(geo_parent[owner == -1], minlength=NCELLS)
    maj = np.where(tally.sum(1) > 0, tally.argmax(1), -1)
    ccap, cdist = assign(ctree, 14, maj, CPW, None)
    cown = maj.copy()
    cown[ccap] = np.arange(P)
    parent = geo_parent.copy()
    muni_xy = {p: np.array([[m["x"], m["y"]] for m in muni if m["prov"] == p]) for p in range(P)}
    for rnd in range(12):                                  # drop hexes that end up showing nothing or counting nobody
        used = set(ccap.tolist())
        for p in range(P):
            mine = np.nonzero(owner == p)[0]
            cells = np.nonzero(cown == p)[0]
            ok = cown[geo_parent[mine]] == p
            parent[mine[ok]] = geo_parent[mine[ok]]
            if (~ok).any():
                _, j = cKDTree(np.column_stack([gx[cells], gy[cells]])).query(np.column_stack([fx[mine[~ok]], fy[mine[~ok]]]))
                parent[mine[~ok]] = cells[j]
            parent[fcap[p]] = ccap[p]                      # the capital's fine hex shows the capital's statistics hex
            _, j = cKDTree(np.column_stack([fx[mine], fy[mine]])).query(muni_xy[p])
            used.update(parent[mine[j]].tolist())
        seen = np.bincount(parent[owner >= 0], minlength=NCELLS)
        empty = [c for c in np.nonzero(cown >= 0)[0] if not seen[c] or c not in used]
        if not empty:
            break
        cown[empty] = -1
    assert not len(empty)
    print("capital -> 25 km hex: moved more than one hex:", [(provs[i]["name"], round(cdist[i])) for i in np.nonzero(cdist > 30)[0]])
    water = np.where(cown >= 0, 0, np.where(fgn > lakes_sea, 4, 1))     # 0 our land, 1 sea, 2 coastal water, 4 a neighbour's land
    cell_owner = np.where(cown >= 0, cown, np.where(fgn > lakes_sea, -3, -1))
    for c in np.nonzero(water == 1)[0]:
        if any(cown[n] >= 0 for n in cfg.neighbours(c)):
            water[c] = 2

    # ------------------------------------------------ municipality -> statistics hex shown at its position
    bad = 0
    for p in range(P):
        mine = np.nonzero(owner == p)[0]
        ms = [m for m in muni if m["prov"] == p]
        _, j = cKDTree(np.column_stack([fx[mine], fy[mine]])).query(np.array([[m["x"], m["y"]] for m in ms]))
        for m, jj in zip(ms, j):
            m["prov"], m["cell"] = int(p), int(parent[mine[jj]])
            m["f"] = int(mine[jj])
        for m in ms:                                       # the capital's own people live in the capital's hex
            if m["id"] == xy[provs[p]["code"]][3]:
                m["cell"], m["f"] = int(ccap[p]), int(fcap[p])
    used = {m["cell"] for m in muni}
    print(f"statistics hexes: {(cown >= 0).sum()} owned, {len([c for c in np.nonzero(cown >= 0)[0] if c not in used])} without a municipality centroid")

    # nearest target country for sea cells (earthquakes offshore, tooltips)
    lt = cKDTree(np.column_stack([fx[owner >= 0], fy[owner >= 0]]))
    dn, jn = lt.query(np.column_stack([gx, gy]))
    own_l = owner[owner >= 0]
    near_c = [cty[own_l[j]] if d < 220 else None for d, j in zip(dn, jn)]
    for i, p in enumerate(provs):
        q, lon, lat, mid, name = xy[p["code"]]
        p.update(cap_name=name, cap_lon=lon, cap_lat=lat, cap_id=mid, cell=int(ccap[i]), fine=int(fcap[i]))
    jdump({"provinces": provs, "regions": list(regions.values()), "municipalities": muni,
           "cell_owner": cell_owner.tolist(), "water": water.tolist(),
           "cell_country": [cty[o] if o >= 0 else None for o in cown], "cell_near": near_c}, os.path.join(BUILD, "geo_base.json"))
    np.savez_compressed(os.path.join(BUILD, "lattice.npz"), owner=owner, parent=parent, lake=lake, urban=urban,
                        land_share=np.minimum((tgt + forpx) / npx_full, 1), islets=np.array(islets, dtype=int))
    np.savez_compressed(os.path.join(BUILD, "raster_owner.npz"), nut=nut.astype(np.int16), foreign=foreign, px=PX)


if __name__ == "__main__":
    main()

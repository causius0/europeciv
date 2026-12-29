#!/usr/bin/env python3
"""Landmarks and infrastructure of the three countries -> build/resources.json + build/heritage.json

  Italy   the published Italian register (Wikidata + UNESCO, raw/it/site_snapshot) with values, ranks and missing places added from
          the same Wikidata queries used for France and Spain; museums that Wikidata lacks come from OpenStreetMap (raw/it/osm)
  France, Spain   tools/wikidata_poi.py, UNESCO components from the official list (whc001)

Every place is checked against the 0.5 km country raster: it must stand on its own country's land, or in the sea nearest to that
country (ports, lighthouses, islands, offshore wind). Overseas territories, the Canaries and places that ended up on a
neighbour's soil are dropped, never moved to the border.
"""
import json, os, re
from collections import Counter, defaultdict

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

from cfg import BUILD, COUNTRIES, FCOLS, FPH, FPW, HEIGHT, ORDER, RAW, SHARED, WIDTH, jdump, jload, to_km
from raster import fine_index
from wiki import get
from wikidata_poi import CATS

SEA_KM = {"port": 6, "lighthouse": 60, "island": 90, "wind": 60, "cape": 5, "marine": 60, "volcano": 150, "lng": 40, "beach": 3, "wonder": 40}
# Inscriptions whose published coordinates are missing or fall abroad: places named in the listing itself
PINNED = {
    "1567": [(5.4236, 49.2083), (2.6858, 50.0506), (2.7192, 50.4011)],     # Douaumont ossuary, Thiepval, Notre-Dame-de-Lorette
    "1276": [(10.1683, 46.2163)],                                          # Rhaetian Railway: its Italian terminus, Tirano
}
NEW_TYPES = [
    {"id": "cape", "name": "Cape", "emoji": "🧭", "category": "tourism", "unit": "", "description": "Capes and headlands: Finisterre, Pointe du Raz, Santa Maria di Leuca."},
    {"id": "marine", "name": "Marine reserve", "emoji": "🐠", "category": "tourism", "unit": "", "description": "Protected areas at sea."},
]
UNIT = {"island": "km²", "lake": "km²", "lighthouse": "m tall", "volcano": "m", "mountain": "m", "nuclear": "MW", "power": "MW"}
TEXT = {
    "hydro": "Hydroelectric stations, most of them in the Alps and Pyrenees.", "wind": "Wind farms, on land and offshore.",
    "solar": "Photovoltaic parks.", "geothermal": "Geothermal stations: Larderello in Tuscany is the world's oldest.",
    "dam": "Dams and reservoirs.", "refinery": "Oil refineries.", "steel": "Steelworks.", "lng": "Liquefied natural gas terminals.",
    "nuclear": "Nuclear power stations. France runs most of Europe's; Spain still runs several; Italy closed all of its own.",
    "ski": "Ski areas of the Alps, Pyrenees, Massif Central, Apennines and Sierra Nevada.",
    "volcano": "Volcanoes, from Etna and Stromboli to the extinct Chaîne des Puys and Olot.",
    "stadium": "Football grounds with capacity where known.", "castle": "Castles and fortresses.", "palace": "Palaces, villas and châteaux.",
    "island": "Islands, in the sea and in lakes and rivers.", "lighthouse": "Lighthouses, with tower height where known.",
    "wonder": "The UNESCO World Heritage List is the map's wonder catalogue: every inscription in Italy, mainland France and Spain, one marker per place.",
}
HERITAGE = ("castle", "palace", "cathedral", "monastery", "archaeology", "theatre", "opera", "synagogue", "roman_villa", "museum")
norm = lambda s: re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s or "")).strip().lower()


class Place:
    def __init__(self):
        ro = np.load(os.path.join(BUILD, "raster_owner.npz"))
        L = np.load(os.path.join(BUILD, "lattice.npz"))
        geo = jload(os.path.join(BUILD, "geo_base.json"))
        self.nut, self.foreign, self.px = ro["nut"].astype(np.int32), ro["foreign"], float(ro["px"])
        self.owner, self.parent = L["owner"], L["parent"]
        self.iso = [p["country"] for p in geo["provinces"]]
        self.d_own, self.i_own = ndimage.distance_transform_edt(self.nut == 0, return_indices=True)
        self.d_for = ndimage.distance_transform_edt(~self.foreign)
        i = np.arange(len(self.owner))
        x, y = (i % FCOLS) * FPW + np.where((i // FCOLS) % 2 == 1, FPW / 2, 0), (i // FCOLS) * FPH
        self.tree = {p: (np.nonzero(self.owner == p)[0], cKDTree(np.column_stack([x, y])[self.owner == p])) for p in range(len(self.iso))}

    def find(self, iso, typ, lon, lat):
        """(province index, 25 km hex, border hex?) or a reason to drop the place"""
        x, y = to_km(lon, lat)
        if not (0 <= x < WIDTH and 0 <= y < HEIGHT):
            return "outside the map (overseas, Canary Islands)"
        r, c = int(y / self.px), int(x / self.px)
        d = self.d_own[r, c] * self.px
        if self.foreign[r, c] and d > 1:                   # 1 km: dams and bridges on a border river
            return "on another country's land"
        if d > SEA_KM.get(typ, 3):
            return "far at sea"
        if d > 1 and self.d_for[r, c] * self.px < d:
            return "nearer to another country"
        p = int(self.nut[self.i_own[0][r, c], self.i_own[1][r, c]]) - 1
        if self.iso[p] != iso:
            return "in another of the three countries"
        f = int(fine_index(np.array([x]), np.array([y]))[0])
        edge = bool(self.owner[f] == -3)                   # own soil, but the hex is mostly the neighbour's: listed, not drawn
        if self.owner[f] != p:
            cells, t = self.tree[p]
            f = int(cells[t.query([x, y])[1]])
        return p, int(self.parent[f]), edge


def unesco_points(iso):
    """[(whc id, site, year, lon, lat)] every component of every inscription"""
    recs = jload(os.path.join(SHARED, "unesco", "whc001.json"))
    out, bare = [], []
    for r in recs:
        if iso not in (r.get("iso_codes") or []):
            continue
        name = re.sub(r"<[^>]+>", "", r["name_en"]).strip()
        comp = json.loads(r["components_list"]) if r.get("components_list") else []
        pts = [(c["longitude"], c["latitude"]) for c in comp if c.get("longitude") is not None]
        if not pts and r.get("geo_point_2d"):
            pts = [(r["geo_point_2d"]["lon"], r["geo_point_2d"]["lat"])]
        if not pts:
            bare.append((str(r["id_no"]), name, r["date_inscribed"]))
        out += [(str(r["id_no"]), name, r["date_inscribed"], lo, la) for lo, la in pts]
    out += [(w, n, y, *xy) for w, n, y in bare for xy in PINNED.get(w, ())]
    for wid, name, year in (b for b in bare if b[0] not in PINNED):                           # listed without coordinates: component ids on Wikidata
        q = 'SELECT DISTINCT ?i ?c WHERE { ?i wdt:P757 ?w ; wdt:P17 wd:%s ; wdt:P625 ?c . FILTER(STRSTARTS(?w, "%s")) }' % (COUNTRIES[iso]["qid"], wid)
        rows = get("https://query.wikidata.org/sparql", {"query": q, "format": "json"})["results"]["bindings"]
        for b in rows:
            lo, la = map(float, b["c"]["value"][6:-1].split())
            out.append((wid, name, year, lo, la))
        print(f"  UNESCO {wid} {name[:50]}: {len(rows)} places from Wikidata")
    return out


def main():
    P, items, drops = Place(), [], defaultdict(Counter)
    snap = jload(os.path.join(RAW, "it", "site_snapshot", "resources.json"))
    types = {t["id"]: {k: v for k, v in t.items() if k != "source"} for t in snap["types"]}
    for t in NEW_TYPES:
        types[t["id"]] = t
    types["wonder"]["emoji"] = "🏛️"
    for t in types.values():
        t["source"] = "unesco_whl" if t["id"] == "wonder" else "wikidata_poi"
        t["unit"] = UNIT.get(t["id"], t["unit"])
        t["description"] = TEXT.get(t["id"], t["description"])
    seen = set()

    def add(iso, typ, name, lon, lat, **kw):
        if not name or re.fullmatch(r"Q\d+", name):
            return False
        k = (typ, norm(name), round(lon, 3), round(lat, 3))
        if k in seen:
            return False
        if typ == "university" and (kw.get("value") or 0) > 400:
            kw["value"] /= 1000                            # entered as students, not thousands
        w = P.find(iso, typ, lon, lat)
        if isinstance(w, str):
            drops[iso][w] += 1
            return False
        seen.add(k)
        items.append({"type": typ, "name": name, "lon": round(lon, 4), "lat": round(lat, 4), "p": w[0], "cell": w[1], **({"edge": 1} if w[2] else {}),
                      **{a: b for a, b in kw.items() if b}})
        return True

    # Italy's register
    wd_it = {t: jload(os.path.join(RAW, "it", "wd2", t + ".json")) for t in CATS}
    by_name = {(t, norm(x["n"])): x for t in CATS for x in wd_it[t]}
    for r in snap["items"]:
        if r["type"] == "museum":
            continue                                       # Wikidata, then OpenStreetMap, below
        x = by_name.get((r["type"], norm(r["name"])))
        near = x and abs(x["lon"] - r["lon"]) < .3 and abs(x["lat"] - r["lat"]) < .3
        add("IT", r["type"], re.sub(r"<[^>]+>", "", r["name"]).strip(), r["lon"], r["lat"], value=(x.get("v") if near else None) or r.get("value"),
            sl=x["sl"] if near else 0, q=x["q"] if near else None, detail=r["detail"] if r.get("detail") not in (None, r["name"], "Museum") else None)
    add("IT", "wonder", "Rhaetian Railway in the Albula / Bernina Landscapes", *PINNED["1276"][0], detail="UNESCO since 2008")
    have = {(i["type"], norm(i["name"])) for i in items}
    extra = Counter()
    for t in CATS:
        if t == "platform":
            continue
        for x in wd_it[t]:
            if (t, norm(x["n"])) not in have and add("IT", t, x["n"], x["lon"], x["lat"], value=x.get("v"), sl=x["sl"], q=x["q"]):
                extra[t] += 1
    print("Italy: added from Wikidata", dict(extra))
    known, spots = {x["q"] for x in wd_it["museum"]}, defaultdict(list)
    for x in wd_it["museum"]:
        spots[norm(x["n"])].append((x["lon"], x["lat"]))
    n = 0
    for e in jload(os.path.join(RAW, "it", "osm", "museums.json"))["elements"]:
        name, at = re.sub(r"<[^>]+>", "", e["tags"]["name"]).strip(), e.get("center", e)
        near = spots[norm(name)]
        if e["tags"].get("wikidata") in known or any(abs(a - at["lon"]) < .02 and abs(b - at["lat"]) < .02 for a, b in near):
            continue                                       # on Wikidata, or mapped twice (a point and its building)
        near.append((at["lon"], at["lat"]))
        n += add("IT", "museum", name, at["lon"], at["lat"])
    print("Italy: museums from OpenStreetMap", n)
    # France, Spain
    for iso in ("FR", "ES"):
        for t in CATS:
            if t == "platform":
                continue                                   # no offshore oil or gas platform is recorded in the three countries
            for x in jload(os.path.join(RAW, iso.lower(), "wd2", t + ".json")):
                add(iso, t, x["n"], x["lon"], x["lat"], value=x.get("v"), sl=x["sl"], q=x["q"])
        per = Counter()
        for wid, name, year, lon, lat in unesco_points(iso):
            x, y = to_km(lon, lat)
            k = (wid, int(x // 45), int(y // 45))
            per[wid] += 1
            if per[wid] > 12 and k in seen:                # 758 rock-art shelters: one marker per neighbourhood after the first twelve
                continue
            if add(iso, "wonder", name, lon, lat, detail=f"UNESCO since {year}", sl=200):
                seen.add(k)
    for iso in ORDER:
        n = Counter(i["type"] for i in items if P.iso[i["p"]] == iso)
        print(iso, sum(n.values()), "items;", n["wonder"], "UNESCO markers for",
              len({i["name"] for i in items if i["type"] == "wonder" and P.iso[i["p"]] == iso}), "sites; dropped", dict(drops[iso]))
    herit = Counter()
    for iso in ORDER:
        for t in HERITAGE:
            for x in jload(os.path.join(RAW, iso.lower(), "wd2", t + ".json")):
                w = P.find(iso, t, x["lon"], x["lat"])
                if not isinstance(w, str):
                    herit[w[1]] += 1
    for i in items:
        if i["type"] == "wonder":
            herit[i["cell"]] += 1
    jdump({str(k): v for k, v in herit.items()}, os.path.join(BUILD, "heritage.json"))
    jdump({"types": [types[k] for k in sorted(types)], "items": items}, os.path.join(BUILD, "resources.json"))


if __name__ == "__main__":
    main()

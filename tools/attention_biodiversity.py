#!/usr/bin/env python3
"""Attention, photographs and biodiversity, measured the same way for all 255 provinces -> build/attention.json

  views   Wikipedia page views (last 60 days) of the capital's article in the country's own language
  photos  photographs on Wikimedia Commons geotagged within 20 km of the capital (search index total, not capped at 500)
  gbif    occurrence records per region in GBIF, via GADM level 1 units
"""
import os, urllib.parse

from capitals import key
from cfg import BUILD, COUNTRIES, RAW, jdump, jload
from wiki import get


def main():
    provs = jload(os.path.join(BUILD, "geo_base.json"))["provinces"]
    caps = jload(os.path.join(RAW, "capitals_cache2.json"))
    # a merged commune and its former parts share a name and a spot: take the article that bears the capital's name,
    # else the one in most languages
    cand = {p["code"]: [q for q, lon, lat in caps.get(p["country"] + p["cap_id"], []) if abs(lon - p["cap_lon"]) + abs(lat - p["cap_lat"]) < .04]
            for p in provs}
    every = sorted({q for c in cand.values() for q in c})
    links = {}
    for i in range(0, len(every), 45):
        d = get("https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode(
            {"action": "wbgetentities", "format": "json", "props": "sitelinks", "ids": "|".join(every[i:i + 45])}))
        links.update({q: e.get("sitelinks", {}) for q, e in d["entities"].items()})
    title = {}
    for p in provs:
        wiki = COUNTRIES[p["country"]]["wiki"] + "wiki"
        found = [(key(links[q][wiki]["title"]) == key(p["cap_name"]), len(links[q]), links[q][wiki]["title"]) for q in cand[p["code"]] if wiki in links[q]]
        if found:
            title[p["code"]] = max(found)[2]

    v = {}
    for iso, meta in COUNTRIES.items():                    # fifty articles per request; long answers continue
        names = {title.get(p["code"], p["cap_name"]): p["code"] for p in provs if p["country"] == iso}
        for i in range(0, len(names), 50):
            q = {"action": "query", "prop": "pageviews", "titles": "|".join(list(names)[i:i + 50]), "redirects": 1, "format": "json"}
            more = {}
            while more is not None:
                d = get(f"https://{meta['wiki']}.wikipedia.org/w/api.php", {**q, **more})
                back = {x["to"]: x["from"] for k in ("normalized", "redirects") for x in d["query"].get(k, [])}
                for pg in d["query"]["pages"].values():
                    if pg.get("pageviews"):
                        t = back.get(pg["title"], pg["title"])
                        v[names[back.get(t, t)]] = sum(x or 0 for x in pg["pageviews"].values())
                more = d.get("continue")

    def photos(p):
        d = get("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(
            {"action": "query", "list": "search", "srsearch": f"nearcoord:20km,{p['cap_lat']},{p['cap_lon']}", "srnamespace": 6,
             "srlimit": 1, "format": "json"}))
        return p["code"], d.get("query", {}).get("searchinfo", {}).get("totalhits")

    v = {p["code"]: v.get(p["code"]) for p in provs}
    c = dict(map(photos, provs))
    regions = jload(os.path.join(BUILD, "geo_base.json"))["regions"]
    gb, names = {}, {}
    for iso, meta in COUNTRIES.items():
        f = get(f"https://api.gbif.org/v1/occurrence/search?gadmGid={meta['gadm']}&limit=0&facet=gadmGid&facetLimit=2000")
        counts = {x["name"]: x["count"] for x in f["facets"][0]["counts"]}
        g = get(f"https://api.gbif.org/v1/geocode/gadm/search?gadmGid={meta['gadm']}&gadmLevel=1&limit=60")
        for u in g["results"]:
            names[iso, key(u["name"])] = counts.get(u["id"])
    alias = {"FR": {}, "ES": {"asturias": "principado de asturias", "madrid": "comunidad de madrid", "murcia": "region de murcia",
             "navarra": "comunidad foral de navarra", "illes balears": "islas baleares", "comunitat valenciana": "comunidad valenciana",
             "catalunya": "cataluna"}, "IT": {"puglia": "apulia", "sicilia": "sicily", "friuli venezia giulia": "friuli venezia giulia"}}
    miss = []
    for r in regions:
        k = key(r["name"].split("/")[0])
        n = names.get((r["country"], k)) or names.get((r["country"], alias[r["country"]].get(k, "")))
        if n is None and r["name"] in ("Ceuta", "Melilla"):
            n = names.get(("ES", "ceuta y melilla"))
        gb[r["code"]] = n
        if n is None:
            miss.append(r["name"])
    print("views", sum(x is not None for x in v.values()), "photos", sum(x is not None for x in c.values()),
          "gbif regions", sum(x is not None for x in gb.values()), "missing", miss, [k for k in names if miss])
    print("no views:", [k for k, x in v.items() if x is None])
    gaps = [k for part in (v, c, gb) for k, x in part.items() if x is None]
    if gaps:
        raise SystemExit(f"no value for {gaps}")
    jdump({"views": v, "photos": c, "gbif": gb}, os.path.join(BUILD, "attention.json"))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Provenance -> site/data/sources.json (full manifest, read when the Almanac's Sources page opens) and sources-index.json (titles only)

The 203 datasets of the Italian map stay in the list; the pan-European ones are added or extended to the three countries.
"""
import csv, glob, hashlib, os

from cfg import BUILD, DATA, ORDER, RAW, SHARED, jdump, jload


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def record(path, url=None):
    meta = jload(path + ".meta.json") if os.path.exists(path + ".meta.json") else {}
    return {"file": os.path.relpath(path, RAW), "url": url or meta.get("url") or "", "sha256": meta.get("sha256") or sha(path), "bytes": os.path.getsize(path)}


def sources():
    out = jload(os.path.join(RAW, "it", "site_snapshot", "sources.json"))
    by = {s["id"]: s for s in out}

    def put(id_, files, **kw):
        s = by.get(id_)
        if not s:
            s = by[id_] = {"id": id_, "title": "", "publisher": "", "homepage": "", "license": "", "vintage": "", "description": "", "files": []}
            out.append(s)
        s.update(kw)
        have = {f["file"] for f in s["files"]}
        s["files"] += [f for f in files if f["file"] not in have]
        s["bytes_total"] = sum(f["bytes"] for f in s["files"])
    S = lambda *p: os.path.join(SHARED, *p)
    # Eurostat: one table per dataset, now sliced for the three countries
    note = {"demo_r_mlifexp": ("demo_r_mlifexp — life expectancy by age, NUTS 2", "Life expectancy at birth of French and Spanish regions (Italy: ISTAT provincial life tables)."),
            "tour_occ_nin3": ("tour_occ_nin3 — tourist nights, NUTS 3", "Nights spent in tourist accommodation by province and department: the Culture yield and the tourism lens."),
            "educ_uoe_enra11": ("educ_uoe_enra11 — tertiary students, NUTS 2", "Students enrolled at ISCED levels 5 to 8 by region: the students lens."),
            "nama_10r_3empers": ("nama_10r_3empers — workers by province and sector, NUTS 3", "People working in each province by branch: shares the regional labour-force totals between provinces."),
            "cens_21ctz_r3": ("cens_21ctz_r3 — 2021 census, population by citizenship, NUTS 3", "Foreign citizens per department and province in France and Spain.")}
    for d in sorted(glob.glob(os.path.join(RAW, "fr", "eurostat_*"))):
        pid = os.path.basename(d)[9:]
        files, last = [], ""
        for iso in ORDER:
            p = os.path.join(RAW, iso.lower(), "eurostat_" + pid, "slice.csv")
            files.append(record(p))
            with open(p, encoding="utf-8") as f:
                last = max([last] + [r["time"] for r in csv.DictReader(f) if r["value"]])
        kw = {"vintage": last}
        if "eurostat_" + pid not in by:
            t, desc = note.get(pid, (pid, "Eurostat regional table."))
            kw.update(title=t, description=desc, publisher="Eurostat", homepage=f"https://ec.europa.eu/eurostat/databrowser/view/{pid}", license="CC-BY 4.0")
        put("eurostat_" + pid, files, **kw)
    by["eurostat_tgs00096"].update(title="tgs00096 — population on 1 January, NUTS 2", description="Residents of each region: the denominator of regional rates. (Not life expectancy, as an earlier version of this list said.)")
    by["eurostat_tour_occ_nin2"]["description"] = "Nights spent in tourist accommodation by region, where the provincial table has a gap."
    eu = dict(publisher="Eurostat GISCO", homepage="https://ec.europa.eu/eurostat/web/gisco", license="© EuroGeographics, free for non-commercial use with attribution")
    put("gisco_lau_2021", [record(S("gisco", "LAU_RG_01M_2021_4326.shp.zip"))], title="GISCO LAU 2021 — communes and municipios", vintage="2021", **eu,
        description="Boundaries and 2021 population of 42,879 French communes and Spanish municipios on the map: which hex each one falls in, and how each department's people are spread.")
    put("gisco_nuts", [record(p) for p in sorted(glob.glob(S("gisco", "NUTS_*.zip")) + glob.glob(S("gisco", "NUTS_*.csv")))], title="GISCO NUTS 2021 and 2024 — regions and provinces", vintage="2021, 2024", **eu,
        description="Outlines and codes of the 255 provinces and departments and their regions: every border on the map. Overseas France (FRY) and the Canary Islands (ES70) are left out.")
    put("gisco_cntr", [record(S("gisco", "CNTR_RG_03M_2024_4326.shp.zip"))], title="GISCO countries 2024", vintage="2024", **eu,
        description="Outlines of the neighbours, drawn as quiet slate land without data.")
    put("worldclim", [record(p) for p in sorted(glob.glob(S("worldclim", "*.zip")))], title="WorldClim v2.1 — temperature and precipitation normals, 10 arc-minutes",
        publisher="WorldClim (Fick & Hijmans 2017)", homepage="https://www.worldclim.org/data/worldclim21.html", license="Free for research and non-commercial use, no redistribution of the raw data", vintage="1970–2000",
        description="Monthly means summed or averaged to annual values over each hex: the temperature and rainfall lenses of all three countries.")
    put("emsc_quakes", [record(p) for iso in ("fr", "es") for p in sorted(glob.glob(os.path.join(RAW, iso, "emsc_quakes", "*.txt")))], title="EMSC earthquake catalogue 2005–2026 (M ≥ 2.5)",
        publisher="European-Mediterranean Seismological Centre", homepage="https://www.seismicportal.eu/fdsnws/event/1/", license="Free with attribution", vintage="2005–2026",
        description="Earthquakes in and around France and Spain for the seismic lens; Italy uses INGV's own catalogue, at the same magnitude threshold.")
    put("wikidata_poi", [record(p, "https://query.wikidata.org/sparql") for iso in ("it", "fr", "es") for p in sorted(glob.glob(os.path.join(RAW, iso, "wd2", "*.json")))],
        title="Wikidata — landmarks and infrastructure in 45 categories", publisher="Wikidata", homepage="https://query.wikidata.org/", license="CC0", vintage="December 2026",
        description="The same 45 queries for each country: castles, lighthouses, ports, power stations, capes, islands and the rest, with height, capacity, power or area where recorded.")
    put("unesco_whl", [record(S("unesco", "whc001.json"))], title="UNESCO World Heritage List", homepage="https://whc.unesco.org/en/list/",
        description="Every inscription in Italy, mainland France and Spain with the coordinates of its component parts. These are the map's wonders.")
    put("aws_terrain", [{"file": os.path.relpath(p, RAW), "url": "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/", "sha256": sha(p), "bytes": os.path.getsize(p)}
                        for p in sorted(glob.glob(S("aws_terrain", "**", "*.png"), recursive=True))])
    ghsl = [record(p) for p in sorted(glob.glob(S("jrc_ghsl", "*.npz")))]
    put("jrc_ghsl", [f for f in ghsl if "built" in f["file"]])
    put("jrc_ghs_pop", [f for f in ghsl if "pop" in f["file"]])
    ne = {n: record(S("natural_earth", n + ".zip"), f"https://naciscdn.org/naturalearth/10m/physical/{n}.zip") for n in
          ("ne_10m_rivers_lake_centerlines", "ne_10m_rivers_europe", "ne_10m_lakes", "ne_10m_lakes_europe", "ne_10m_coastline", "ne_10m_land")}
    put("natural_earth_rivers", [ne["ne_10m_rivers_lake_centerlines"], ne["ne_10m_rivers_europe"]])
    put("natural_earth_lakes", [ne["ne_10m_lakes"], ne["ne_10m_lakes_europe"]])
    put("natural_earth_coastline", [ne["ne_10m_coastline"], ne["ne_10m_land"]])
    by["open_meteo_era5"]["description"] = "Climate normals of the earlier Italy-only map. Superseded by WorldClim, which covers the three countries on the same terms; kept for the record."
    att = dict(file="build/attention.json", sha256=sha(os.path.join(BUILD, "attention.json")), bytes=os.path.getsize(os.path.join(BUILD, "attention.json")))
    put("wikimedia_pageviews", [{**att, "url": "https://it.wikipedia.org/w/api.php?action=query&prop=pageviews"}], title="Wikipedia page views of provincial capitals", vintage="November–December 2026",
        description="Views over 60 days of the article on each provincial capital in Italian, French or Spanish Wikipedia: the attention lens.")
    put("wikimedia_commons", [{**att, "url": "https://commons.wikimedia.org/w/api.php"}], title="Wikimedia Commons — geotagged photos around provincial capitals", vintage="December 2026",
        description="Photographs located within 20 km of each provincial capital: the photo lens.")
    put("gbif_regions", [{**att, "url": "https://api.gbif.org/v1/occurrence/search"}], vintage="December 2026",
        description="Species-occurrence records per region of the three countries: the biodiversity lens.")
    lm = os.path.join(DATA, "landmarks.json")
    by["wikipedia_landmarks"]["files"] = [{"file": "site/data/landmarks.json", "url": "https://en.wikipedia.org/w/api.php", "sha256": sha(lm), "bytes": os.path.getsize(lm)}]
    by["wikipedia_landmarks"].update(vintage="December 2026", bytes_total=os.path.getsize(lm))
    for s in out:
        for f in s["files"]:
            f["url"] = f["url"].split("&geo=")[0]          # the list of 200 region codes says nothing to a reader
    jdump(out, os.path.join(DATA, "sources.json"))
    jdump({"count": len(out), "pub": {s["id"]: [s["title"], s["publisher"]] for s in out}}, os.path.join(DATA, "sources-index.json"))
    print(len(out), "datasets")


if __name__ == "__main__":
    sources()

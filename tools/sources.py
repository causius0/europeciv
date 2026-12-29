#!/usr/bin/env python3
"""Provenance -> site/data/sources.json (full manifest, read when the Almanac's Sources page opens) and sources-index.json (titles only)

Only what the build reads is listed, each dataset with its own files and the address they came from. Titles and licences of the older
ones come from the list of the Italian map (raw/it/site_snapshot), whose hundred unused downloads are left out.
"""
import csv, glob, hashlib, os

from cfg import BUILD, DATA, ORDER, RAW, SHARED, jdump, jload
from eurostat import PULLS
from quakes import EMSC, INGV


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def record(path, url=None):
    meta = jload(path + ".meta.json") if os.path.exists(path + ".meta.json") else {}
    return {"file": os.path.relpath(path, RAW), "url": url or meta.get("url") or "", "sha256": meta.get("sha256") or sha(path), "bytes": os.path.getsize(path)}


KEEP = {"istat_limits", "istat_demo_posas", "istat_demo_p2", "istat_demo_str", "istat_demo_tvm", "ingv_quakes", "osm_museums", "unesco_whl", "aws_terrain",
        "jrc_ghsl", "natural_earth_rivers", "natural_earth_lakes", "natural_earth_coastline", "natural_earth_urban_areas", "eurostat_geo",
        "wikimedia_pageviews", "wikimedia_commons", "gbif_regions", "wikipedia_landmarks"} | {"eurostat_" + p[0] for p in PULLS}


def tiles(paths, folder, url):
    """hundreds of map tiles as one line; the checksum covers all of them, in name order"""
    h = hashlib.sha256("".join(sha(p) for p in paths).encode()).hexdigest()
    return {"file": f"{folder} ({len(paths)} tiles)", "url": url, "sha256": h, "bytes": sum(os.path.getsize(p) for p in paths)}


def sources():
    out = [{**s, "files": []} for s in jload(os.path.join(RAW, "it", "site_snapshot", "sources.json")) if s["id"] in KEEP]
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
    for pid in sorted(p[0] for p in PULLS):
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
    by["eurostat_lfst_r_lfu3rt"].update(title="lfst_r_lfu3rt — unemployment rate, NUTS 2", description="Unemployment rate 15+ by region (labour-force survey). Eurostat has no provincial rate, so the provinces of a region share one.")
    put("eurostat_geo", [record(S("eurostat", "geo_codelist.json"))], title="Eurostat GEO codelist", description="Current NUTS codes of the three countries, used to slice every Eurostat table.")
    IT = lambda *p: os.path.join(RAW, "it", *p)
    put("istat_limits", [record(IT("istat_limits_2024", "Limiti01012024_g.zip"))])
    put("istat_demo_posas", [record(IT("istat_demo", "POSAS_2026_it_Comuni.zip"))],
        description="Resident population of every comune by single year of age and sex. Hex population, city residents and the age lens in Italy derive from it.")
    put("istat_demo_p2", [record(IT("istat_demo", "p2", "P2_2025_it_Comuni.zip"))])
    put("istat_demo_str", [record(IT("istat_str", "STRASA_2026_it_Comuni.zip"))])
    put("istat_demo_tvm", [record(IT("istat_demo", "tvm", "datiprovincialicompleti2024.zip"))])
    put("ingv_quakes", [record(p, INGV) for p in sorted(glob.glob(IT("ingv_quakes", "*.txt")))], title="INGV seismic catalogue 2005–2026 (M ≥ 2.5)",
        description="Every recorded earthquake in and around Italy with magnitude and location, summed per hex into released energy.")
    put("osm_museums", [record(IT("osm", "museums.json"))], vintage="December 2026",
        description="Museums tagged in OpenStreetMap inside Italy; those that Wikidata lacks are added to the map.")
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
    put("emsc_quakes", [record(p, EMSC) for iso in ("fr", "es") for p in sorted(glob.glob(os.path.join(RAW, iso, "emsc_quakes", "*.txt")))], title="EMSC earthquake catalogue 2005–2026 (M ≥ 2.5)",
        publisher="European-Mediterranean Seismological Centre", homepage="https://www.seismicportal.eu/fdsnws/event/1/", license="Free with attribution", vintage="2005–2026",
        description="Earthquakes in and around France and Spain for the seismic lens; Italy uses INGV's own catalogue, at the same magnitude threshold.")
    put("wikidata_poi", [record(p, "https://query.wikidata.org/sparql") for iso in ("it", "fr", "es") for p in sorted(glob.glob(os.path.join(RAW, iso, "wd2", "*.json")))],
        title="Wikidata — landmarks and infrastructure in 45 categories", publisher="Wikidata", homepage="https://query.wikidata.org/", license="CC0", vintage="December 2026",
        description="The same 45 queries for each country: castles, lighthouses, ports, power stations, capes, islands and the rest, with height, capacity, power or area where recorded.")
    put("unesco_whl", [record(S("unesco", "whc001.json"))], title="UNESCO World Heritage List", homepage="https://whc.unesco.org/en/list/",
        description="Every inscription in Italy, mainland France and Spain with the coordinates of its component parts. These are the map's wonders.")
    put("aws_terrain", [tiles(sorted(glob.glob(S("aws_terrain", "*.png"))), "shared/aws_terrain", "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/")])
    put("jrc_ghsl", [record(p) for p in sorted(glob.glob(S("jrc_ghsl", "built_*.npz")))])
    ne = {n: record(S("natural_earth", n + ".zip"), f"https://naciscdn.org/naturalearth/10m/physical/{n}.zip") for n in
          ("ne_10m_rivers_lake_centerlines", "ne_10m_rivers_europe", "ne_10m_lakes", "ne_10m_lakes_europe", "ne_10m_coastline", "ne_10m_land")}
    put("natural_earth_rivers", [ne["ne_10m_rivers_lake_centerlines"], ne["ne_10m_rivers_europe"]])
    put("natural_earth_lakes", [ne["ne_10m_lakes"], ne["ne_10m_lakes_europe"]])
    put("natural_earth_coastline", [ne["ne_10m_coastline"], ne["ne_10m_land"]])
    put("natural_earth_urban_areas", [record(S("natural_earth", "ne_10m_urban_areas.zip"), "https://naciscdn.org/naturalearth/10m/cultural/ne_10m_urban_areas.zip")],
        description="Extents of towns, drawn as urban terrain.")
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
        assert s["files"] and all(f["url"].startswith("https://") for f in s["files"]), s["id"]
        for f in s["files"]:
            f["url"] = f["url"].split("&geo=")[0]          # the list of 200 region codes says nothing to a reader
    jdump(out, os.path.join(DATA, "sources.json"))
    jdump({"count": len(out), "pub": {s["id"]: [s["title"], s["publisher"]] for s in out}}, os.path.join(DATA, "sources-index.json"))
    print(len(out), "datasets")


if __name__ == "__main__":
    sources()

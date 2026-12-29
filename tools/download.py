#!/usr/bin/env python3
"""Everything the pipeline needs and raw/ does not have yet (about 0.2 GB here; tools/raster.py reads another 0.2 GB on its first run)

  release asset  Eurostat, ISTAT, INGV, EMSC, Wikidata and Wikipedia answers as used for the published map, so a rebuild gives the same
                 numbers although the live sources move on
  publishers     GISCO, Natural Earth, WorldClim, UNESCO, OpenStreetMap: fetched from their own servers. So is any ISTAT file or the Eurostat
                 code list when it is missing or deleted
"""
import hashlib, json, os, subprocess, sys, tarfile, urllib.parse, zipfile

from cfg import RAW, ROOT, SHARED, UA, jdump

INPUTS = "https://github.com/causius0/europeciv/releases/download/inputs-2026-12/inputs.tar.gz"
SHA256 = "b6eb639ba714d8c4151ac284e96bcfa4c60f5a037a95179f411a201e0655991c"
GISCO, NE = "https://gisco-services.ec.europa.eu/distribution/v2/", "https://naciscdn.org/naturalearth/10m/"
WC = "https://geodata.ucdavis.edu/climate/worldclim/2_1/base/"
OSM = "https://overpass-api.de/api/interpreter?" + urllib.parse.urlencode({"data": '[out:json][timeout:240];area["ISO3166-1"="IT"][admin_level=2]->.it;nwr["tourism"="museum"]["name"](area.it);out center tags;'})
ISTAT = "https://demo.istat.it/data/"
ITALY = [  # path in raw/it, address, folder to unpack into
    ("istat_demo/POSAS_2026_it_Comuni.zip", ISTAT + "posas/POSAS_2026_it_Comuni.zip", None),
    ("istat_str/STRASA_2026_it_Comuni.zip", ISTAT + "strasa/STRASA_2026_it_Comuni.zip", None),
    ("istat_demo/p2/P2_2025_it_Comuni.zip", ISTAT + "p2/P2_2025_it_Comuni.zip", None),
    ("istat_demo/tvm/datiprovincialicompleti2024.zip", ISTAT + "tvm/datiprovincialicompleti2024.zip", None),
    ("istat_limits_2024/Limiti01012024_g.zip", "https://www.istat.it/storage/cartografia/confini_amministrativi/generalizzati/2024/Limiti01012024_g.zip", "istat_limits_2024"),
    ("osm/museums.json", OSM, None),
]
FILES = [  # path in raw/shared, address, folder to unpack into
    ("eurostat/geo_codelist.json", "https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/codelist/ESTAT/GEO/?format=JSON", None),
    ("gisco/CNTR_RG_03M_2024_4326.shp.zip", GISCO + "countries/shp/CNTR_RG_03M_2024_4326.shp.zip", "gisco/cntr_2024"),
    ("gisco/NUTS_RG_03M_2021_4326.shp.zip", GISCO + "nuts/shp/NUTS_RG_03M_2021_4326.shp.zip", "gisco/nuts_2021"),
    ("gisco/NUTS_RG_03M_2024_4326.shp.zip", GISCO + "nuts/shp/NUTS_RG_03M_2024_4326.shp.zip", None),
    ("gisco/NUTS_AT_2024.csv", GISCO + "nuts/csv/NUTS_AT_2024.csv", None),
    ("gisco/LAU_RG_01M_2021_4326.shp.zip", GISCO + "lau/shp/LAU_RG_01M_2021_4326.shp.zip", "gisco/lau_2021"),
    *((f"natural_earth/{n}.zip", f"{NE}physical/{n}.zip", None) for n in ("ne_10m_coastline", "ne_10m_land", "ne_10m_lakes", "ne_10m_lakes_europe",
                                                                         "ne_10m_rivers_europe", "ne_10m_rivers_lake_centerlines")),
    ("natural_earth/ne_10m_urban_areas.zip", NE + "cultural/ne_10m_urban_areas.zip", None),
    ("worldclim/wc2.1_10m_prec.zip", WC + "wc2.1_10m_prec.zip", None),
    ("worldclim/wc2.1_10m_tavg.zip", WC + "wc2.1_10m_tavg.zip", None),
    ("unesco/whc001.json", "https://data.unesco.org/api/explore/v2.1/catalog/datasets/whc001/exports/json", None),
]


def fetch(url, dest):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    print("  ", os.path.relpath(dest, ROOT), flush=True)
    subprocess.run(["curl", "-sS", "-L", "--fail", "--retry", "3", "-m", "900", "-A", UA, url, "-o", dest + ".tmp"], check=True)
    if url == OSM:                                         # a busy Overpass server answers 200 with a remark and few or no elements
        with open(dest + ".tmp", encoding="utf-8") as f:
            d = json.load(f)
        if d.get("remark") or len(d["elements"]) < 5000:
            sys.exit("OpenStreetMap gave an incomplete answer; try again later")
    os.replace(dest + ".tmp", dest)
    jdump({"url": url}, dest + ".meta.json")               # tools/sources.py cites it


def inputs():
    if os.path.exists(os.path.join(RAW, "it", "site_snapshot", "resources.json")):
        return
    tar = os.path.join(RAW, "inputs.tar.gz")
    if not os.path.exists(tar):
        fetch(INPUTS, tar)
    got = hashlib.sha256(open(tar, "rb").read()).hexdigest()
    if got != SHA256:
        os.remove(tar)
        sys.exit(f"inputs.tar.gz has the wrong checksum ({got}); try again")
    with tarfile.open(tar) as t:
        for m in t.getmembers():
            path = os.path.normpath(m.name)
            if not m.isfile() or path.startswith(("/", "..")) or not path.startswith("raw" + os.sep):
                sys.exit("unexpected entry " + m.name)
        t.extractall(ROOT)
    os.remove(tar)
    os.remove(tar + ".meta.json")


def main():
    inputs()
    for base, path, url, folder in [(os.path.join(RAW, "it"), *f) for f in ITALY] + [(SHARED, *f) for f in FILES]:
        dest = os.path.join(base, path)
        new = not os.path.exists(dest)
        if new:
            fetch(url, dest)
        if folder and (new or not os.path.isdir(os.path.join(base, folder))):
            with zipfile.ZipFile(dest) as z:
                z.extractall(os.path.join(base, folder))


if __name__ == "__main__":
    main()

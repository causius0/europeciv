#!/usr/bin/env python3
"""Everything the pipeline needs and raw/ does not have yet (about 0.2 GB here; tools/raster.py reads another 0.4 GB on its first run)

  release asset  Eurostat, ISTAT, INGV, EMSC, Wikidata and Wikipedia answers as used for the published map, so a rebuild gives the same
                 numbers although the live sources move on
  publishers     GISCO, Natural Earth, WorldClim, UNESCO: fetched from their own servers
"""
import hashlib, os, subprocess, sys, tarfile, zipfile

from cfg import RAW, ROOT, SHARED, UA, jdump

INPUTS = "https://github.com/causius0/europeciv/releases/download/inputs-2026-12/inputs.tar.gz"
SHA256 = "b6eb639ba714d8c4151ac284e96bcfa4c60f5a037a95179f411a201e0655991c"
GISCO, NE = "https://gisco-services.ec.europa.eu/distribution/v2/", "https://naciscdn.org/naturalearth/10m/"
WC = "https://geodata.ucdavis.edu/climate/worldclim/2_1/base/"
FILES = [  # path in raw/shared, address, folder to unpack into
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
    for path, url, folder in FILES:
        dest = os.path.join(SHARED, path)
        if not os.path.exists(dest):
            fetch(url, dest)
        if folder and not os.path.isdir(os.path.join(SHARED, folder)):
            with zipfile.ZipFile(dest) as z:
                z.extractall(os.path.join(SHARED, folder))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Earthquakes M>=2.5 since 2005 on the unified grid -> build/quakes_hex.json

Italy's own INGV catalogue inside Italy's frame; EMSC (EMSC-CSEM FDSN service) for France and Spain. A hex belongs to
one country, so each hex reads one catalogue and nothing is counted twice.
Years that raw/ does not have are fetched first.
    python3 tools/quakes.py
"""
import concurrent.futures as cf
import glob, json, math, os, subprocess, time
from collections import defaultdict

from cfg import BUILD, COUNTRIES, RAW, UA, jdump, jload, nearest_cell, to_km

EMSC = "https://www.seismicportal.eu/fdsnws/event/1/query"
INGV = "https://webservices.ingv.it/fdsnws/event/1/query"
INGV_FRAME = (6.0, 35.2, 19.0, 47.4)
YEARS = range(2005, 2027)
HEAD = "#EventID|Time|Latitude|Longitude|Depth/km|Author|Catalog|Contributor|ContributorID|MagType|Magnitude|MagAuthor|EventLocationName\n"


def fetch(iso, year):
    """one catalogue year, unless raw/ has it"""
    italy = iso == "IT"
    dest = os.path.join(RAW, iso.lower(), *(("ingv_quakes", f"ingv_{year}.txt") if italy else ("emsc_quakes", f"emsc_{year}.txt")))
    if os.path.exists(dest):
        return
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    x0, y0, x1, y1 = INGV_FRAME if italy else COUNTRIES[iso]["bbox"]
    url = (f"{INGV if italy else EMSC}?starttime={year}-01-01T00:00:00&endtime={year}-12-31T23:59:59&minlat={y0}&maxlat={y1}"
           f"&minlon={x0}&maxlon={x1}&minmagnitude=2.5&format=text&limit={10000 if italy else 20000}")
    for a in range(4):
        p = subprocess.run(["curl", "-4", "-sS", "-L", "-m", "90", "-w", "\n%{http_code}", "-A", UA, url],
                           capture_output=True, text=True)
        body, _, code = p.stdout.rpartition("\n")
        if code == "204":
            body, code = HEAD, "200"
        if p.returncode == 0 and code == "200" and "|" in body[:300]:
            with open(dest + ".tmp", "w", encoding="utf-8") as f:
                f.write(body)
            os.replace(dest + ".tmp", dest)
            with open(dest + ".meta.json", "w") as f:
                json.dump({"url": url}, f)
            return
        time.sleep(3 + 4 * a)
    raise SystemExit(f"earthquakes {iso} {year}: no answer (HTTP {code})")     # a missing year would look like a quiet one


def events(iso):
    sub, pre = ("ingv_quakes", "ingv") if iso == "IT" else ("emsc_quakes", "emsc")
    seen = set()
    for p in sorted(glob.glob(os.path.join(RAW, iso.lower(), sub, f"{pre}_*.txt"))):
        for line in open(p, encoding="utf-8", errors="replace"):
            f = line.rstrip("\n").split("|")
            if line.startswith("#") or len(f) < 11 or f[0] in seen:
                continue
            seen.add(f[0])
            try:
                yield float(f[3]), float(f[2]), float(f[10]), f[1][:10], f[12].strip() if len(f) > 12 else ""
            except ValueError:
                continue


def main():
    with cf.ThreadPoolExecutor(3) as ex:
        list(ex.map(lambda t: fetch(*t), [(iso, y) for iso in COUNTRIES for y in YEARS]))
    geo = jload(os.path.join(BUILD, "geo_base.json"))
    owner = geo["cell_country"]
    en, cnt, mx, big = defaultdict(float), defaultdict(int), {}, []
    for iso in COUNTRIES:
        n = 0
        for lon, lat, mag, day, place in events(iso):
            c = nearest_cell(*to_km(lon, lat))
            if c < 0:
                continue
            o = owner[c]
            if o != iso and not (o is None and geo["cell_near"][c] == iso):
                continue
            n += 1
            en[c] += 10 ** (1.5 * mag + 4.8)
            cnt[c] += 1
            mx[c] = max(mx.get(c, 0), mag)
            if mag >= 5:
                big.append([round(mag, 1), day, round(lon, 3), round(lat, 3), place, iso])
        print(f"  {iso}: {n:,} events binned")
    jdump({"cells": {str(c): {"count": cnt[c], "energy_log": round(math.log10(max(en[c], 1e4) / 1e4), 3),
                              "max_mag": round(mx[c], 1)} for c in cnt},
           "big": sorted(big, reverse=True)[:120]}, os.path.join(BUILD, "quakes_hex.json"))


if __name__ == "__main__":
    main()

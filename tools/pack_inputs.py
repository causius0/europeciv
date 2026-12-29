#!/usr/bin/env python3
"""Maintainers: pack the openly licensed downloads into inputs.tar.gz, the release asset that tools/download.py fetches.

Only what the pipeline reads, and never anything we may not pass on: WorldClim, GISCO, JRC, Natural Earth, UNESCO and terrain files
(raw/shared) come from their publishers. Prints the SHA-256 to put into tools/download.py.
"""
import glob, hashlib, os, tarfile

from cfg import RAW

PARTS = ["capitals_cache.json", "capitals_cache2.json", "wiki_cache/*.json", "??/eurostat_*/slice.csv*", "??/wd2/*.json", "??/emsc_quakes/*.txt*",
         "it/ingv_quakes/*", "it/istat_demo/**", "it/istat_limits_2024/**", "it/istat_str/**", "it/osm/*", "shared/eurostat/*", "it/site_snapshot/*.json"]
files = sorted({f for p in PARTS for f in glob.glob(os.path.join(RAW, p), recursive=True) if os.path.isfile(f)})


def plain(t):
    t.uid = t.gid = 0
    t.uname = t.gname = ""
    return t


with tarfile.open("inputs.tar.gz", "w:gz") as tar:
    for f in files:
        tar.add(f, "raw/" + os.path.relpath(f, RAW), filter=plain)
print(len(files), "files", os.path.getsize("inputs.tar.gz"), "bytes", hashlib.sha256(open("inputs.tar.gz", "rb").read()).hexdigest())

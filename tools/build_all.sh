#!/bin/sh
# Rebuild site/data. The first run downloads about 0.4 GB into raw/; later runs take half a minute. Delete a file in raw/ to fetch it again.
set -e
cd "$(dirname "$0")/.."
PY=${PYTHON:-python3}
$PY tools/download.py                 # inputs that raw/ does not have yet
$PY tools/capitals.py                 # official seats of the 255 provinces
$PY tools/geometry.py                 # boundaries -> 8.3 km drawing lattice + 25 km data hexes
$PY tools/raster.py                   # elevation, built-up land
$PY tools/quakes.py                   # INGV, EMSC
$PY tools/build_hd.py                 # world_hd.json
$PY tools/build_resources.py          # landmarks and infrastructure, UNESCO
$PY tools/attention_biodiversity.py   # Wikipedia, Commons, GBIF
$PY tools/build_world.py              # world, cities, nation, lenses
$PY tools/hydro.py                    # rivers and lakes
$PY tools/landmarks.py                # stories
$PY tools/split_resources.py          # resources.json + resources-core.json
$PY tools/sources.py                  # provenance
$PY tools/audit.py                    # must end with "the audit passes"

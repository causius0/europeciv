# EuropeCiv: Italy, France and Spain as a strategy game

The real Italy, France and Spain on one 4X strategy map: one projection, one hex lattice, 255 cities with Civ yields, 25 lenses on a
single colour scale, 167,000 landmarks, all from public data.

Inspired by (and aesthetically modelled on) Andrej Karpathy's [usaciv](https://karpathy.ai/usaciv/).

**Play it: [causio.si/europeciv](https://causio.si/europeciv)**

![The map: Italy, France and Spain on one hex grid](docs/map.png)

**Run it:** `npm start`, or `cd site && python3 -m http.server 8123`, then open `http://localhost:8123/`. No build step and no dependencies: plain
HTML, JS, Canvas and static JSON.

**Join in:** corrections, landmarks, lenses, translations and new countries are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md).

## What's on the map

| | Italy | France | Spain |
|---|---|---|---|
| Cities | 107 provinces and metropolitan cities | 96 départements | 52 provinces, with Ceuta and Melilla |
| Regions | 20 | 13 | 18 |
| Municipalities | 7,899 | 34,836 | 8,043 |

Overseas France (`FRY`) and the Canary Islands (`ES70`) are left out of the map and of every total. Neighbours are slate land without data.

- **Two lattices.** 25 km hexes carry the numbers; 8.3 km hexes draw the coast, relief, borders and terrain art. A municipality is counted
  in a hex of its own province, so hexes add up to provinces and provinces to countries. Every capital owns its own hex.
- **Scope.** `★ Europe ▾` shows totals and rankings of all three countries or one, and flies there. The map always holds all three.
- **Icons.** Every badge drawn is in `window.__ICON_HITS`, so ports, lighthouses, islands and wind farms answer to the mouse at sea as on
  land. Hovering redraws only the overlay.
- **Yields.** Food = farm jobs, Production = industry jobs, Gold = GDP, Science = R&D staff (FTE), Culture = tourist nights.

**Deep links:** `?country=IT|FR|ES` · `?lens=<id>` · `?city=<name|NUTS code|ISTAT code>` · `?region=<name>` · `?explorer=<metric>` ·
`?pedia=<page>`. **Keys:** `L` lenses, `E` Explorer, `A` Almanac, `/` search, `?` help.

## Data

One pan-European baseline for the three countries, with no national scraper for France or Spain:

| Source | Used for |
|---|---|
| Eurostat regional tables | people, GDP, jobs, unemployment, income, health, tourism, R&D, students, cars |
| GISCO LAU 2021, NUTS 2021/2024, countries 2024 | boundaries; how people are spread inside a province |
| JRC GHSL (AWS mirror), AWS Terrain, Natural Earth | built-up land, relief, rivers, lakes, towns |
| WorldClim v2.1 | temperature and rain, 1970–2000 |
| EMSC (France, Spain), INGV (Italy) | earthquakes, M ≥ 2.5 since 2005 |
| Wikidata, UNESCO, Wikipedia, Commons, GBIF; OpenStreetMap (Italian museums) | landmarks, wonders, stories, attention, photos, biodiversity |

`tools/adapters/it_istat.py` is the only national adapter: for Italy it replaces the baseline with ISTAT's comune-level residents, ages,
foreigners, births and deaths, and its provincial life tables. The full manifest, with licences and SHA-256, is `site/data/sources.json`.

Known limits: unemployment, income, beds, students and researchers are published by region, so a region's provinces share one rate.
Foreign residents in France and Spain are from the 2021 census.

## Rebuild the data

You only need this to change the data; the published files are in `site/data/`.

```bash
pip install -r requirements.txt
tools/build_all.sh
```

The first run downloads about 0.4 GB into `raw/`: a [release archive](../../releases) with the Eurostat, ISTAT, INGV, EMSC, Wikidata and Wikipedia
answers used for the published map, and the rest from its publishers. Later runs take half a minute. It ends with `tools/audit.py`, which
checks the published files against Eurostat totals, GISCO outlines and the capital-hex rules. To refresh one source, delete its files in `raw/`
and build again; Eurostat and Wikidata have their own fetchers (`tools/eurostat.py IT`, `tools/wikidata_poi.py IT`, likewise `FR` and `ES`).

## Licences

The code is [MIT](LICENSE). **The data in `site/data/` is not covered by it**: it is not ours to license and keeps the terms of its sources, listed one by one in `site/data/sources.json`:
mostly CC BY 4.0 and CC0. Three need care when you reuse them:

- Boundaries: © EuroGeographics (GISCO), free for **non-commercial** use with attribution. WorldClim is also for non-commercial use.
- Italian museums in `site/data/resources*.json` include OpenStreetMap data, © OpenStreetMap contributors, ODbL.
- Landmark stories in `site/data/landmarks.json` are from Wikipedia, CC BY-SA 4.0.

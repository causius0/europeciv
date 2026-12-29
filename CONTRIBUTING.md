# Contributing to EuropeCiv

Thank you for helping. Small fixes can go straight to a pull request. For anything bigger, open an issue first so we agree on the approach.

You need no permission and no data downloads to work on the map itself.

## Set up

```bash
git clone https://github.com/YOUR-NAME/europeciv && cd europeciv    # your fork
npm start                                                           # http://localhost:8123
```

To run the checks (Node 20+, Python 3.9+):

```bash
npm install && npx playwright install chromium && npm test    # uses the map in a browser
pip install -r requirements.txt
python3 tools/audit.py --published                            # checks the data files
```

Both run on every pull request. When one is merged into `main` and they pass, it goes live at
[causio.si/europeciv](https://causio.si/europeciv) within minutes.

## Where things are

| You want to change | Look at |
|---|---|
| How the map is drawn: terrain, borders, icons, labels | `site/js/render/map.v4.js`, `hd.js`, `hdart.js` |
| Mouse, keyboard, links, which country is selected | `site/js/main.js`, `camera.js` |
| Panels, lenses, Explorer, search, help | `site/js/ui/ui.js` |
| The Almanac | `site/js/ui/pedia.js` |
| Names, texts and sources of the lenses | `tools/lens_text.json` |
| Which landmarks have a story | `FEATURED` in `tools/landmarks.py` |
| Landmark types and their Wikidata queries | `tools/wikidata_poi.py` |
| How cities, yields and lenses are computed | `tools/build_world.py` |
| Projection, grid, countries | `tools/cfg.py` |

Files in `site/data/` are generated. Change the tool that writes them, run `tools/build_all.sh`, and commit both. A hand edit is lost at the
next build. A wrong landmark is best corrected on Wikidata itself.

## House rules

- **One screen, one scale.** All countries share one map, and a lens uses one colour scale for all of them.
- **One source for all countries.** Prefer a pan-European dataset. National data only refines it, behind an adapter such as `tools/adapters/it_istat.py`.
- **Real data only.** Every number has a public source with a licence that allows reuse, listed in `tools/sources.py`. No estimates by hand; gaps stay visible.
- **Rates are averaged by residents**, never by hex.
- **Every capital owns its hex**, no place lies on a neighbour's land, and totals match Eurostat. The audit enforces this.
- **Every icon answers to the mouse**, and hovering never redraws the map (`renderStatic`).
- **No dependencies in `site/`.** Plain JavaScript modules, no build step, no trackers. A new module goes into the import map in `site/index.html`.

## Adding a country

This is the biggest thing you can do, and it touches everything, so please open an issue first. In outline: add it to `COUNTRIES` and `ORDER` in
`tools/cfg.py`, widen the map frame there, fetch its slices with `tools/eurostat.py`, `wikidata_poi.py` and `quakes.py`, and extend the expected
counts in `tools/audit.py`. A few places still name the three countries one by one (search for `"FR"`); making them read `COUNTRIES` is a
welcome first step.

## Being kind

Be friendly and assume good faith. Borders, names and languages are sensitive: the map follows Eurostat's regions and takes no position.
Comments that attack people are removed.

By contributing you agree that your code is published under the [MIT licence](LICENSE).

#!/usr/bin/env python3
"""Points of interest from Wikidata, one query per category and country, same query everywhere.

    python3 tools/wikidata_poi.py [IT FR ES] [--only=lighthouse,island]

Writes raw/<iso>/wd2/<type>.json: [{q, n, lon, lat, v?, sl}] (v in the category's display unit, sl = number of
Wikipedia editions with an article, used to decide which icon wins when several share a place).
Classes were checked label by label: earlier versions asked for archaeological sites when they meant lighthouses,
and read "melting point" (P2101) for power output and "Pokedex number" (P1112) for stadium seats.
"""
import concurrent.futures as cf
import json, os, re, subprocess, sys, time

from cfg import COUNTRIES, ORDER, RAW, UA

ENDPOINT = "https://query.wikidata.org/sparql"
# type: (classes, quantity property, normalise units?, multiplier)
CATS = {
    "airport": (["Q62447"], "P3872", False, 1e-6),
    "aqueduct": (["Q474"], None, 0, 0),
    "archaeology": (["Q839954"], None, 0, 0),
    "beach": (["Q40080"], None, 0, 0),
    "bridge": (["Q12280"], None, 0, 0),
    "cape": (["Q185113"], None, 0, 0),
    "castle": (["Q23413"], None, 0, 0),
    "cathedral": (["Q2977", "Q120560"], None, 0, 0),
    "cave": (["Q35509"], None, 0, 0),
    "dam": (["Q12323"], None, 0, 0),
    "geothermal": (["Q30565277"], "P2109", True, 1e-6),
    "glacier": (["Q35666"], None, 0, 0),
    "hospital": (["Q16917"], "P6801", False, 1),
    "hydro": (["Q15911738"], "P2109", True, 1e-6),
    "institute": (["Q31855"], None, 0, 0),
    "island": (["Q23442"], "P2046", True, 1e-6),
    "lake": (["Q23397"], "P2046", True, 1e-6),
    "library": (["Q7075"], None, 0, 0),
    "lighthouse": (["Q39715"], "P2048", True, 1),
    "lng": (["Q15709854"], None, 0, 0),
    "marine": (["Q1367500"], None, 0, 0),
    "military": (["Q245016"], None, 0, 0),
    "mine": (["Q820477"], None, 0, 0),
    "monastery": (["Q44613"], None, 0, 0),
    "mountain": (["Q8502"], "P2044", True, 1),
    "museum": (["Q33506"], None, 0, 0),
    "nuclear": (["Q134447"], "P2109", True, 1e-6),
    "observatory": (["Q62832"], None, 0, 0),
    "opera": (["Q153562"], None, 0, 0),
    "palace": (["Q16560", "Q751876"], None, 0, 0),
    "platform": (["Q689880"], None, 0, 0),
    "port": (["Q44782"], None, 0, 0),
    "power": (["Q159719"], "P2109", True, 1e-6),
    "refinery": (["Q12353044"], None, 0, 0),
    "roman_villa": (["Q918230"], None, 0, 0),
    "ski": (["Q130003"], None, 0, 0),
    "solar": (["Q1003207"], "P2109", True, 1e-6),
    "spa": (["Q1004887"], None, 0, 0),
    "stadium": (["Q1154710"], "P1083", False, 1e-3),
    "steel": (["Q2069494"], None, 0, 0),
    "synagogue": (["Q34627"], None, 0, 0),
    "theatre": (["Q24354"], None, 0, 0),
    "university": (["Q3918"], "P2196", False, 1e-3),
    "volcano": (["Q8072"], "P2044", True, 1),
    "wind": (["Q194356"], "P2109", True, 1e-6),
}


def sparql(iso, typ, cls=None):
    classes, prop, norm, _ = CATS[typ]
    cls = cls or classes[0]
    c = COUNTRIES[iso]
    val = ""
    if prop:
        path = f"p:{prop}/psn:{prop}/wikibase:quantityAmount" if norm else f"wdt:{prop}"
        val = f"OPTIONAL {{ ?i {path} ?v }}"
    return f"""SELECT ?i ?iLabel ?coord ?v ?sl WHERE {{
  ?i wdt:P17 wd:{c['qid']} ; wdt:P31/wdt:P279* wd:{cls} ; wdt:P625 ?coord ; wikibase:sitelinks ?sl .
  FILTER NOT EXISTS {{ ?i wdt:P576 ?gone }}
  {val}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "{c['langs']}". }}
}}"""


def fetch(iso, typ):
    dest = os.path.join(RAW, iso.lower(), "wd2", typ + ".json")
    if os.path.exists(dest):
        return f"{iso} {typ}: cached"
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    mult = CATS[typ][3]
    out = {}
    for cls in CATS[typ][0]:                       # one class per query: two in a VALUES block time out
        err = add(iso, typ, cls, mult, out)
        if err:
            return f"{iso} {typ}: FAILED {err}"
    with open(dest + ".tmp", "w", encoding="utf-8") as f:
        json.dump(list(out.values()), f, ensure_ascii=False, separators=(",", ":"))
    os.replace(dest + ".tmp", dest)
    return f"{iso} {typ}: {len(out)}"


def add(iso, typ, cls, mult, out):
    err = ""
    for attempt in range(5):
        p = subprocess.run(["curl", "-4", "-sS", "-m", "100", "-A", UA, "-H", "Accept: application/sparql-results+json",
                            "--data-urlencode", "query=" + sparql(iso, typ, cls), ENDPOINT], capture_output=True, text=True)
        try:
            rows = json.loads(p.stdout)["results"]["bindings"]
        except (ValueError, KeyError):
            err = (p.stderr or p.stdout)[:120].replace("\n", " ")
            time.sleep(8 + 15 * attempt)
            continue
        for b in rows:
            m = re.match(r"Point\(([-0-9.]+) ([-0-9.]+)\)", b["coord"]["value"])
            q = b["i"]["value"].rsplit("/", 1)[-1]
            name = b.get("iLabel", {}).get("value", "")
            if not m or not name or re.fullmatch(r"Q\d+", name):
                continue                                     # nothing to show on a tooltip
            e = out.setdefault(q, {"q": q, "n": name, "lon": round(float(m[1]), 4), "lat": round(float(m[2]), 4),
                                   "sl": int(b["sl"]["value"])})
            if "v" in b:
                try:
                    v = float(b["v"]["value"]) * mult
                except ValueError:
                    continue
                if v > e.get("v", 0):
                    e["v"] = float(f"{v:.4g}")
        return None
    return err or "no answer"


def main():
    isos = [a for a in sys.argv[1:] if a in ORDER] or list(ORDER)
    only = next((a[7:].split(",") for a in sys.argv[1:] if a.startswith("--only=")), list(CATS))
    with cf.ThreadPoolExecutor(3) as ex:
        for f in cf.as_completed([ex.submit(fetch, i, t) for t in only for i in isos]):
            print(f.result(), flush=True)


if __name__ == "__main__":
    main()

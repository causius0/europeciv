#!/usr/bin/env python3
"""Landmark stories -> site/data/landmarks.json, build/landmark_tags.json

For every UNESCO World Heritage site on the map and the curated FEATURED list: the lead and the first paragraphs of the History
section of its English Wikipedia article (quoted, CC BY-SA 4.0), with facts from Wikidata. The texts already published for Italy are
kept as they are (raw/it/site_snapshot/landmarks.json).

FEATURED = (country, type, English Wikipedia title). The title is resolved to its Wikidata item and the item must be one of the map's
places of that type, so a wrong title cannot attach a story to the wrong marker.
"""
import json, os, re, sys, urllib.parse

from cfg import BUILD, COUNTRIES, DATA, RAW, SHARED, jdump, jload
from build_resources import norm
from wiki import get

WIKI = "https://en.wikipedia.org/w/api.php"
FEATURED = [
    ("IT", "lighthouse", "Lighthouse of Genoa"), ("IT", "volcano", "Stromboli"), ("IT", "volcano", "Mount Vesuvius"), ("IT", "island", "Capri"),
    ("IT", "island", "Elba"), ("IT", "island", "Lampedusa"), ("IT", "port", "Port of Trieste"), ("IT", "port", "Port of Genoa"),
    ("IT", "island", "Pantelleria"), ("IT", "cape", "Capo Passero"), ("IT", "opera", "La Scala"), ("IT", "lighthouse", "Punta Penna Lighthouse"),
    ("FR", "lighthouse", "Ar Men"), ("FR", "lighthouse", "La Jument"), ("FR", "lighthouse", "Phare d'Eckmühl"), ("FR", "lighthouse", "Lighthouse of the Whales"),
    ("FR", "lighthouse", "Île Vierge Lighthouse"), ("FR", "lighthouse", "Phare du Creac'h"), ("FR", "lighthouse", "Kéréon Lighthouse"),
    ("FR", "island", "Belle Île"), ("FR", "island", "Ushant"), ("FR", "island", "Porquerolles"), ("FR", "island", "Île de Ré"), ("FR", "island", "Oléron"),
    ("FR", "island", "Île d'Yeu"), ("FR", "island", "Noirmoutier"), ("FR", "island", "Île de Sein"),
    ("FR", "port", "Port of Le Havre"), ("FR", "port", "Marseille-Fos Port"), ("FR", "port", "Port of Calais"), ("FR", "port", "Old Port of Marseille"),
    ("FR", "cape", "Pointe du Raz"), ("FR", "cape", "Cap Gris-Nez"), ("FR", "cape", "Cap Corse"), ("FR", "castle", "Fort Boyard (fortification)"),
    ("FR", "castle", "Château d'If"), ("FR", "stadium", "Stade de France"), ("FR", "stadium", "Stade Vélodrome"), ("FR", "palace", "Château de Chenonceau"),
    ("FR", "palace", "Château de Chambord"), ("FR", "castle", "Château de Chambord"), ("FR", "bridge", "Millau Viaduct"), ("FR", "museum", "Louvre"),
    ("FR", "opera", "Palais Garnier"), ("FR", "mountain", "Mont Blanc"), ("FR", "volcano", "Puy de Dôme"), ("FR", "cathedral", "Strasbourg Cathedral"),
    ("FR", "dam", "Lac de Serre-Ponçon"), ("FR", "wind", "Saint-Nazaire Offshore Wind Farm"),
    ("ES", "lighthouse", "Tower of Hercules"), ("ES", "lighthouse", "Chipiona Light"), ("ES", "lighthouse", "Cabo de Palos Lighthouse"),
    ("ES", "lighthouse", "Cape Finisterre Lighthouse"), ("ES", "lighthouse", "Cape Trafalgar Lighthouse"), ("ES", "lighthouse", "Portopí Lighthouse"),
    ("ES", "lighthouse", "Formentor Lighthouse"), ("ES", "lighthouse", "Matxitxako Lighthouse"),
    ("ES", "island", "Ibiza"), ("ES", "island", "Formentera"), ("ES", "island", "Menorca"), ("ES", "island", "Mallorca"), ("ES", "island", "Cabrera, Balearic Islands"),
    ("ES", "island", "Cíes Islands"), ("ES", "island", "Tabarca"), ("ES", "island", "Alboran Island"), ("ES", "island", "Columbretes Islands"),
    ("ES", "port", "Port of Barcelona"), ("ES", "port", "Port of Valencia"), ("ES", "port", "Port of Algeciras"), ("ES", "port", "Port of Bilbao"),
    ("ES", "cape", "Cape Finisterre"), ("ES", "cape", "Cap de Creus"), ("ES", "cape", "Cabo de Gata"), ("ES", "cape", "Cape Trafalgar"), ("ES", "cape", "Punta de Tarifa"),
    ("ES", "stadium", "Camp Nou"), ("ES", "stadium", "Santiago Bernabéu Stadium"), ("ES", "museum", "Museo del Prado"), ("ES", "museum", "Guggenheim Museum Bilbao"),
    ("ES", "castle", "Alcázar of Segovia"), ("ES", "mountain", "Mulhacén"), ("ES", "mountain", "Aneto"), ("ES", "palace", "Royal Palace of Madrid"),
    ("ES", "opera", "Liceu"), ("ES", "dam", "Aldeadávila Dam"), ("ES", "monastery", "Montserrat Abbey"), ("ES", "monastery", "Santa Maria de Montserrat Abbey"),
]
# UNESCO sites whose Wikidata item has no English article or a misleading one
TITLES = {"162": "Amiens Cathedral", "80": "Mont-Saint-Michel", "600": "Banks of the Seine", "868": "World Heritage Sites of the Routes of Santiago de Compostela in France",
          "1567": "Funerary and memory sites of the First World War (Western Front)", "933": "Loire Valley", "495": "Grande Île, Strasbourg",
          "493": "Quartier Royal", "845": "Historic Fortified City of Carcassonne", "669": "Camino de Santiago", "320": "Works of Antoni Gaudí",
          "318": "El Escorial", "384": "Old Town of Cáceres", "1618": "Paseo del Prado",
          "1371": "Serra de Tramuntana", "1434": "Chaîne des Puys", "1528": "Talaiot", "163": "Roman Theatre of Orange", "1635": "Nice",
          "203": "Royal Saltworks at Arc-et-Senans", "258": "Scandola Nature Reserve", "311": "Aqueduct of Segovia", "312": "Santa María del Naranco",
          "348": "Walls of Ávila", "381": "Salamanca", "383": "Seville Cathedral", "522": "Úbeda", "601": "Reims Cathedral", "781": "Cuenca, Spain",
          "804": "Palau de la Música Catalana", "876": "Alcalá de Henares"}


def trim(text, limit):
    """whole sentences up to about `limit` characters"""
    text = re.sub(r"\s*\([^()]*(?:pronunciation|listen|IPA|pronounced|ⓘ)[^()]*\)", "", text).strip()
    out = ""
    for para in (p.strip() for p in text.split("\n") if p.strip()):
        for sent in re.split(r"(?<=[.!?])\s+", para):
            if len(out) + len(sent) > limit:
                return out.strip()
            out += sent + " "
        out = out.strip() + "\n\n"
    return out.strip()


def resolve(titles):
    """{title: (canonical title, Wikidata item, coordinates)}"""
    out = {}
    for i in range(0, len(titles), 50):
        part = titles[i:i + 50]
        d = get(WIKI, {"action": "query", "prop": "pageprops|coordinates", "colimit": 50, "ppprop": "wikibase_item", "titles": "|".join(part), "redirects": 1, "format": "json"})["query"]
        norm_ = {x["from"]: x["to"] for x in d.get("normalized", [])}
        red = {x["from"]: x["to"] for x in d.get("redirects", [])}
        pages = {p["title"]: p for p in d["pages"].values()}
        for t in part:
            c = norm_.get(t, t)
            p = pages.get(red.get(c, c))
            if p and "missing" not in p:
                out[t] = (p["title"], p.get("pageprops", {}).get("wikibase_item"), (p.get("coordinates") or [None])[0])
    return out


def article(title):
    """(lead, history) from the plain text of the whole article"""
    d = get(WIKI, {"action": "query", "prop": "extracts", "explaintext": 1, "titles": title, "format": "json", "redirects": 1})
    text = next(iter(d["query"]["pages"].values())).get("extract") or ""
    lead = trim(text.split("\n==")[0], 700)
    m = re.search(r"\n==+\s*(History|Historical background|History and description|Background|Construction|Origins)\s*==+\n(.+?)(?=\n==[^=]|\Z)", text, re.S)
    if not m:
        return lead, None
    body = re.sub(r"\n?===.*?===\n", "\n", m[2]).strip()
    return lead, trim("\n".join(p for p in body.split("\n") if len(p.strip()) > 60), 900) or None


def year(iso, prec):
    bc, y = iso.startswith("-"), int(re.match(r"[+-]?(\d+)", iso)[1])
    era = " BC" if bc else ""
    if prec >= 9:
        return f"{y}{era}"
    if prec == 8:
        return f"{y // 10 * 10}s{era}"
    if prec == 7:
        c = (y - 1) // 100 + 1
        return f"{c}{'th' if 10 <= c % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(c % 10, 'th')} century{era}"


def main():
    res = jload(os.path.join(BUILD, "resources.json"))["items"]
    old = jload(os.path.join(RAW, "it", "site_snapshot", "landmarks.json"))["landmarks"]
    present = {norm(i["name"]) for i in res if i["type"] == "wonder"}
    recs = {str(r["id_no"]): r for r in jload(os.path.join(SHARED, "unesco", "whc001.json"))}
    want = {}
    for w, r in recs.items():
        name = re.sub(r"<[^>]+>", "", r["name_en"]).strip()
        if norm(name) in present and norm(name) not in old:
            want[w] = (name, r["date_inscribed"])
    print(len(old), "stories kept,", len(want), "UNESCO stories to write")
    q = """SELECT ?item ?whc ?title ?links WHERE { VALUES ?whc { %s } ?item wdt:P757 ?whc .
           ?art schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> ; schema:name ?title . ?item wikibase:sitelinks ?links }"""
    rows = get("https://query.wikidata.org/sparql", {"query": q % " ".join(f'"{w}"' for w in sorted(want)), "format": "json"})["results"]["bindings"]
    best = {}
    for b in rows:
        k = (int(b["links"]["value"]), b["item"]["value"].rsplit("/", 1)[1], b["title"]["value"])
        best[b["whc"]["value"]] = max(best.get(b["whc"]["value"], k), k)
    feats = [f[2] for f in FEATURED]
    titles = resolve(sorted(set(feats + [TITLES[w] for w in want if w in TITLES] + [want[w][0] for w in want if w not in best])))
    jobs = []                                              # (key, name, qid, title, inscription)
    for w, (name, yr) in sorted(want.items()):
        t = titles.get(TITLES.get(w)) or ((best[w][2], best[w][1]) if w in best else titles.get(name))
        if not t:
            print("  no article for", w, name)
            continue
        jobs.append((norm(name), name, t[1], t[0], f"inscribed {yr} (site {w})"))
    places = {(i["type"], i["q"]): i for i in res if i.get("q")}
    tags, extra, done = [], [], set()
    for iso, typ, title in FEATURED:
        t = titles.get(title)
        if not t or t[1] in done:
            print("  no article:" if not t else "  twice:", title)
            continue
        i = places.get((typ, t[1]))
        if not i and t[2]:
            i = {"name": re.sub(r" \(.*\)$|, Balearic Islands", "", t[0])}
            extra.append([iso, typ, i["name"], t[2]["lon"], t[2]["lat"], t[1]])
        if not i:
            print("  no place:", title)
            continue
        done.add(t[1])
        key = t[1].lower()
        tags.append([typ, t[1], key])
        jobs.append((key, i["name"], t[1], t[0], None))
    facts = {}
    ids = sorted({j[2] for j in jobs if j[2]})
    q = """SELECT ?item ?inception ?prec ?archLabel ?cap ?h WHERE { VALUES ?item { %s }
           OPTIONAL { ?item p:P571/psv:P571 [ wikibase:timeValue ?inception ; wikibase:timePrecision ?prec ] } OPTIONAL { ?item wdt:P84 ?arch }
           OPTIONAL { ?item wdt:P1083 ?cap } OPTIONAL { ?item wdt:P2048 ?h }
           SERVICE wikibase:label { bd:serviceParam wikibase:language "en,fr,es,it". } }"""
    for b in get("https://query.wikidata.org/sparql", {"query": q % " ".join("wd:" + i for i in ids), "format": "json"})["results"]["bindings"]:
        f = facts.setdefault(b["item"]["value"].rsplit("/", 1)[1], {"arch": set()})
        if "inception" in b:
            f.setdefault("built", year(b["inception"]["value"], int(b["prec"]["value"])))
        if "archLabel" in b and not re.match(r"^(Q\d+|t\d+|http)", b["archLabel"]["value"]):
            f["arch"].add(b["archLabel"]["value"])
        if "cap" in b:
            f["cap"] = int(float(b["cap"]["value"]))
    out = dict(old)
    for n, (key, name, qid, title, unesco) in enumerate(jobs):
        lead, hist = article(title)
        if not lead:
            print("  empty article:", title)
            continue
        f, x = facts.get(qid, {"arch": set()}), {}
        if f.get("built") and not unesco:
            x["Built"] = f["built"]
        if f["arch"] and len(f["arch"]) <= 4:
            x["Architect"] = ", ".join(sorted(f["arch"]))
        if f.get("cap") and not unesco:
            x["Capacity"] = f"{f['cap']:,}"
        if unesco:
            x["UNESCO World Heritage"] = unesco
        out[key] = {"qid": qid, "name": name, "wikidata": f"https://www.wikidata.org/wiki/{qid}", "facts": x, "title": title, "summary": lead,
                    "url": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_")), "license": "CC BY-SA 4.0", "source": "Wikipedia"}
        if hist and hist[:120] not in lead:
            out[key]["history"] = hist
    jdump({"note": "Landmark texts quoted from English Wikipedia (CC BY-SA 4.0); facts from Wikidata (CC0).", "landmarks": out},
          os.path.join(DATA, "landmarks.json"))
    jdump(extra, os.path.join(BUILD, "landmark_extra.json"))
    jdump(tags, os.path.join(BUILD, "landmark_tags.json"))
    print(len(out), "stories,", sum("history" in v for v in out.values()), "with history,", len(tags), "featured outside the UNESCO list")


if __name__ == "__main__":
    main()

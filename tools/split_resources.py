#!/usr/bin/env python3
"""build/resources.json + landmark stories -> site/data/resources.json, resources-core.json (first paint)

Resources are published as columns (site/js/data.js turns them back into records): 167,000 places in about half the bytes the
67,000 Italian ones took as records. resources-core.json has the same layout with the wonders, the landmarks that have a story and
the best-known places, so the map has icons before the full file arrives.
"""
import os

from cfg import BUILD, DATA, jdump, jload
from build_resources import Place, norm

CORE = 1500
FEATURED_IT = {"basilica di san nicola", "stadio san nicola"}
CAPACITY = {"stadio san nicola": 58.27}


def columns(items, types, partial):
    items = sorted(items, key=lambda i: (i["type"], i["p"], i["name"]))
    out = {"v": 3, "partial": partial, "types": types, "runs": [], "name": [i["name"] for i in items],
           "lon": [round(i["lon"] * 1e4) for i in items], "lat": [round(i["lat"] * 1e4) for i in items], "p": [], "cell": [],
           "sl": [i.get("sl", 0) for i in items]}
    for i in items:
        if not out["runs"] or out["runs"][-1][0] != i["type"]:
            out["runs"].append([i["type"], 0])
        out["runs"][-1][1] += 1
        for k in ("p", "cell"):
            if out[k] and out[k][-2] == i[k]:
                out[k][-1] += 1
            else:
                out[k] += [i[k], 1]
    for k in ("value", "detail", "lm", "featured", "edge"):     # sparse: position, value, position, value...
        s = []
        for n, i in enumerate(items):
            if i.get(k):
                v = i[k]
                s += [n, (round(v, 2) if isinstance(v, float) else v)]
        out[k] = s
    return out


def resources():
    d = jload(os.path.join(BUILD, "resources.json"))
    stories = jload(os.path.join(DATA, "landmarks.json"))["landmarks"]
    tag = {(t, q): k for t, q, k in jload(os.path.join(BUILD, "landmark_tags.json"))}
    items, seen = [], set()
    place = Place()
    for iso, typ, name, lon, lat, q in jload(os.path.join(BUILD, "landmark_extra.json")):
        w = place.find(iso, typ, lon, lat)                 # well-known places that Wikidata files under another class
        if isinstance(w, str):
            print("  left out:", name, w)
        else:
            d["items"].append({"type": typ, "name": name, "lon": lon, "lat": lat, "p": w[0], "cell": w[1], "q": q, "sl": 60})
    for i in d["items"]:
        k = norm(i["name"])
        if i["type"] == "wonder" and k in stories:
            i["lm"] = k
        elif (i["type"], i.get("q")) in tag:
            i["lm"], i["featured"] = tag[i["type"], i["q"]], 1
        elif k in FEATURED_IT and i["type"] in ("cathedral", "stadium"):
            if k in seen:
                continue                                   # the register holds the basilica twice
            seen.add(k)
            i["lm"], i["featured"] = k, 1
            i["value"] = i.get("value") or CAPACITY.get(k)
        items.append(i)
    n = {}
    for i in items:
        n[i["type"]] = n.get(i["type"], 0) + 1
    types = [t for t in d["types"] if n.get(t["id"])]
    jdump(columns(items, types, False), os.path.join(DATA, "resources.json"))
    top = sorted((i for i in items if i["type"] not in ("wonder", "museum", "library")), key=lambda i: -i.get("sl", 0))[:CORE]
    core = [i for i in items if i["type"] == "wonder" or i.get("lm")] + [i for i in top if not i.get("lm")]
    jdump({**columns(core, types, True), "counts": n}, os.path.join(DATA, "resources-core.json"))
    print(len(items), "places,", len(types), "types,", sum(1 for i in items if i.get("lm")), "with a story;", len(core), "in the core file")


if __name__ == "__main__":
    resources()

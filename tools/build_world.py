#!/usr/bin/env python3
"""Statistics of the unified map -> site/data/{world,cities,nation,lenses}.json

The baseline is identical for Italy, France and Spain: Eurostat NUTS 3 where it exists, NUTS 2 otherwise. Italy's national
adapter (adapters/it_istat.py) then replaces what ISTAT publishes in more detail: residents, ages, foreigners, births and deaths
per comune, life expectancy per province. Every rate is averaged with people as weights; amounts are never spread as rates.
"""
import csv, math, os, sys
from collections import defaultdict

import numpy as np

import climate
from adapters import it_istat
from capitals import REGIONAL, REGIONAL_N3
from cfg import (BUILD, COLS, COUNTRIES, CPH, CPW, DATA, FCOLS, FPH, FPW, HEIGHT, NCELLS, ORDER, R, RAW, ROWS, WIDTH, centre, jdump, jload,
                 to_lonlat)

LENS_ORDER = ["density", "age", "foreign", "nat_growth", "unemployment", "gdp_pc", "income", "built", "elevation", "relief", "quakes",
              "tourism", "beds", "life_expect", "researchers", "students", "vehicles", "industry", "internet", "climate", "rain",
              "heritage", "attention", "photos", "biodiversity"]


def slices(pid, **want):
    """{geo: {year: value}} over the three countries, for one combination of dimensions"""
    out, dims = defaultdict(dict), defaultdict(set)
    for iso in ORDER:
        with open(os.path.join(RAW, iso.lower(), f"eurostat_{pid}", "slice.csv"), encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["value"] and all(r.get(k) == v for k, v in want.items()):
                    out[r["geo"]][r["time"]] = float(r["value"])
                    for k, v in r.items():
                        dims[k].add(v)
    loose = {k: sorted(v) for k, v in dims.items() if len(v) > 1 and k not in ("geo", "time", "value")}
    if loose:                                              # otherwise the last row of the file would win silently
        raise SystemExit(f"{pid}: choose one of {loose}")
    return out


def last(series, geo, before=None):
    s = {y: v for y, v in series.get(geo, {}).items() if not before or y <= before}
    return s[max(s)] if s else None


def main():
    geo = jload(os.path.join(BUILD, "geo_base.json"))
    provs, regions, muni = geo["provinces"], {r["code"]: r for r in geo["regions"]}, geo["municipalities"]
    P = len(provs)
    owner = np.array(geo["cell_owner"])
    hd = np.load(os.path.join(BUILD, "hd.npz"))
    lat_ = np.load(os.path.join(BUILD, "lattice.npz"))
    fowner, parent = lat_["owner"], lat_["parent"]
    rast = {int(k): v for k, v in jload(os.path.join(BUILD, "raster_hex.json")).items()}
    quakes = {int(k): v for k, v in jload(os.path.join(BUILD, "quakes_hex.json"))["cells"].items()}

    # ------------------------------------------------------------ people
    pop3 = slices("demo_r_pjangrp3", age="TOTAL", sex="T")
    by_prov = defaultdict(list)
    for m in muni:
        by_prov[m["prov"]].append(m)
    paths = {"raw_country": os.path.join(RAW, "it"), "raw": RAW}
    known = {m["id"] for m in muni if m["c"] == "IT"} | set(it_istat.MERGED)
    posas = it_istat.merged(it_istat.load_posas(paths, known)[0])
    foreign, demo = it_istat.merged(it_istat.load_strasa(paths, known)), it_istat.merged(it_istat.load_p2(paths, known))
    tvm = it_istat.load_tvm_life_expectancy(paths, [p for p in provs if p["country"] == "IT"])
    pop_year = {}
    for i, p in enumerate(provs):
        ms = by_prov[i]
        if p["country"] == "IT":
            for m in ms:
                m["pop"] = posas[m["id"]]["pop"] if m["id"] in posas else 0
            pop_year["IT"] = 2026
        else:                                              # GISCO LAU 2021 weights, scaled to the latest NUTS 3 total
            total = last(pop3, p["code"])
            pop_year[p["country"]] = int(max(pop3[p["code"]]))
            w = np.array([max(m["pop21"], 0) for m in ms], float)
            x = w / w.sum() * total
            fl = np.floor(x).astype(int)
            for j in np.argsort(fl - x)[:int(round(total - fl.sum()))]:
                fl[j] += 1
            for m, v in zip(ms, fl.tolist()):
                m["pop"] = v
    pop = np.array([sum(m["pop"] for m in by_prov[i]) for i in range(P)])
    n2 = [p["nuts2"] for p in provs]
    n2pop = defaultdict(int)
    for c, v in zip(n2, pop.tolist()):
        n2pop[c] += v
    share = np.array([v / n2pop[c] for c, v in zip(n2, pop)])

    def split(total2, detail3):
        """NUTS 2 amount shared by a NUTS 3 distribution (population where the distribution is missing)"""
        s = defaultdict(float)
        for p in provs:
            s[p["nuts2"]] += last(detail3, p["code"]) or 0
        have = {c: all(last(detail3, p["code"]) is not None for p in provs if p["nuts2"] == c) for c in set(n2)}
        out = []
        for i, p in enumerate(provs):
            t = last(total2, p["nuts2"])
            out.append(None if t is None else t * (last(detail3, p["code"]) / s[p["nuts2"]] if have[p["nuts2"]] and s[p["nuts2"]] else share[i]))
        return out

    # ------------------------------------------------------------ money and work
    gdp3 = slices("nama_10r_3gdp", unit="MIO_EUR")
    gdp2 = slices("nama_10r_2gdp", unit="MIO_EUR")
    gdp_year = min(max(gdp2[c]) for c in set(n2))
    g2 = {c: {gdp_year: gdp2[c][gdp_year]} for c in set(n2)}
    gdp = [v * 1e6 for v in split(g2, {k: {y: v for y, v in s.items() if y <= gdp_year} for k, s in gdp3.items()})]
    unemp = slices("lfst_r_lfu3rt", isced11="TOTAL")
    inc, pop2 = slices("tgs00036"), slices("demo_r_pjangrp3", age="TOTAL", sex="T")
    income2 = {c: last(inc, c) * 1e6 / (pop2[c].get(max(inc[c])) or last(pop2, c)) for c in set(n2)}
    lfs = {k: slices("lfst_r_lfe2en2", nace_r2=k) for k in ("TOTAL", "A", "B-E", "F", "G-I", "J", "M_N", "O-Q", "R-U")}
    wp = {k: slices("nama_10r_3empers", nace_r2=k) for k in ("TOTAL", "A", "B-E", "F", "G-J", "K-N", "O-U")}
    grain = {"A": "A", "B-E": "B-E", "F": "F", "G-I": "G-J", "J": "G-J", "M_N": "K-N", "O-Q": "O-U", "R-U": "O-U", "TOTAL": "TOTAL"}
    emp = {k: split(v, wp[grain[k]]) for k, v in lfs.items()}
    JOBS = {"agriculture": "A", "industry": "B-E", "construction": "F", "trade_transport_hospitality": "G-I", "information": "J",
            "professional_science": "M_N", "public_admin": "O-Q", "arts_other": "R-U"}

    # ------------------------------------------------------------ life, knowledge
    med, dep = slices("demo_r_pjanind3", indic_de="MEDAGEPOP"), slices("demo_r_pjanind3", indic_de="DEPRATIO1")
    birth, death = slices("demo_r_gind3", indic_de="LBIRTH"), slices("demo_r_gind3", indic_de="DEATH")
    life, beds = slices("demo_r_mlifexp", age="Y_LT1", unit="YR"), slices("tgs00064")
    ctz_for, ctz_tot = slices("cens_21ctz_r3", citizen="FOR", sex="T"), slices("cens_21ctz_r3", citizen="TOTAL", sex="T")
    n3nights, n2nights = slices("tour_occ_nin3", unit="NR", c_resid="TOTAL", nace_r2="I551-I553"), slices("tour_occ_nin2", unit="NR", c_resid="TOTAL", nace_r2="I551-I553")
    rd_p, rd_e = slices("rd_p_persreg", unit="FTE"), slices("rd_e_gerdreg", unit="MIO_EUR")
    rse = slices("tgs00043")
    ter = [slices("educ_uoe_enra11", isced11=k) for k in ("ED5", "ED6", "ED7", "ED8")]
    cars, web, air = slices("tran_r_vehst", vehicle="CAR"), slices("tgs00050"), slices("tgs00077", unit="THS_PAS")
    att = jload(os.path.join(BUILD, "attention.json"))

    def students2(c):
        years = set.intersection(*[set(t.get(c, {})) for t in ter[1:3]])
        y = max(years) if years else None
        return sum(t.get(c, {}).get(y, 0) for t in ter) if y else None

    def cars2(c):                                          # France reports cars for its regions (NUTS 1)
        for code in (c, c[:3]):
            if code in cars:
                base = last(pop2, code)
                if base is None:
                    base = sum(v for k, v in n2pop.items() if k.startswith(code))
                return last(cars, code) / base
        return None

    legacy = {c["sigla"]: c["id"] for c in jload(os.path.join(RAW, "it", "site_snapshot", "cities.json"))}
    cities = []
    for i, p in enumerate(provs):
        ms, iso, c2, c3 = by_prov[i], p["country"], p["nuts2"], p["code"]
        n = int(pop[i])
        area = sum(m["area"] for m in ms)
        if iso == "IT":
            b, d = (sum(demo.get(m["id"], {}).get(k, 0) for m in ms) for k in ("births", "deaths"))
            fr, le = sum(foreign.get(m["id"], 0) for m in ms), tvm.get(p["code"]) or last(life, c2)
        else:
            y = max(set(birth[c3]) & set(death[c3]))
            b, d = birth[c3][y], death[c3][y]
            fr, le = n * last(ctz_for, c3) / last(ctz_tot, c3), last(life, c2)
        series = {y: round(v) for y, v in sorted(pop3[c3].items())}
        ys = sorted(series)
        jobs = {k: round(emp[s][i] * 1000) for k, s in JOBS.items() if emp[s][i] is not None}
        jobs = {k: jobs.get(k, 0) for k in JOBS}           # too few to publish (farming in Ceuta)
        employed = emp["TOTAL"][i] * 1000
        jobs["other"] = max(0, round(employed - sum(jobs.values())))
        nights = last(n3nights, c3) or last(n2nights, c3) or last(n2nights, c2) * share[i]
        hc, st = last(rd_p, c2), students2(c2)
        esh = emp["TOTAL"][i] / sum(emp["TOTAL"][j] for j in range(P) if n2[j] == c2)
        r = regions[p["reg"]]
        x, y_ = centre(p["cell"])
        capital = p["name"] in REGIONAL if iso == "IT" else c3 in REGIONAL_N3
        cities.append({
            "id": c3, "country": iso, "name": p["name"], "full": f"{p['name']} ({p['sigla']}), {r['name']}", "sigla": p["sigla"],
            **({"istat": legacy[p["sigla"]]} if iso == "IT" else {}), "region": r["name"], "reg": p["reg"], "nuts3": c3, "nuts2": c2, "tipo": p["tipo"], "metro": p["metro"], "capital": capital,
            "x": round(x, 1), "y": round(y_, 1), "cell": p["cell"], "fine": p["fine"],
            "cap_name": p["cap_name"], "cap_lon": p["cap_lon"], "cap_lat": p["cap_lat"],
            "population": n, "area_km2": round(area, 1), "density": round(n / area, 1), "comuni_count": len(ms),
            "yields": {"food": jobs["agriculture"], "production": jobs["industry"], "gold": round(gdp[i]),
                       "science": round(hc * esh) if hc else 0, "culture": round(nights)},
            "jobs": jobs, "employed": round(employed), "gdp": round(gdp[i]), "gdp_year": gdp_year, "gdp_pc": round(gdp[i] / n),
            "income_pps": round(income2[c2]), "unemployment": last(unemp, c2), "median_age": last(med, c3), "dependency": last(dep, c3),
            "life_expect": round(le, 2), "hospital_beds_pc": last(beds, c2), "tourism_nights": round(nights),
            "tourism_pc": round(nights / n, 1), "researchers": round(hc * esh) if hc else None,
            "researchers_share": round(last(rse, c2) * 10, 1) if last(rse, c2) is not None else None,
            "rd_mio": round(last(rd_e, c2) * esh) if last(rd_e, c2) is not None else None,
            "students": round(st * share[i]) if st else None, "students_pc": round(st / n2pop[c2] * 1000, 1) if st else None,
            "vehicles": round(cars2(c2) * n) if cars2(c2) else None, "cars_pc": round(cars2(c2), 3) if cars2(c2) else None,
            "industry_share": round(emp["B-E"][i] / emp["TOTAL"][i] * 100, 1), "internet_share": last(web, c2),
            "air_pax": round(last(air, c2) * 1000 * share[i]) if last(air, c2) else None,
            "foreign": round(fr), "foreign_pct": round(fr / n * 100, 1), "births": round(b), "deaths": round(d),
            "nat_growth": round((b - d) / n * 1000, 2), "pop_series": series,
            "growth": round((series[ys[-1]] / series[ys[0]]) ** (1 / (int(ys[-1]) - int(ys[0]))) - 1, 4), "growth_years": [ys[0], ys[-1]],
        })
    capname = {c["reg"]: c["name"] for c in cities if c["capital"]}
    for c in cities:
        c["region_capital_name"] = capname[c["reg"]]
    jdump(cities, os.path.join(DATA, "cities.json"))

    # ------------------------------------------------------------ nations
    def total(cs, iso):
        y = {k: sum(c["yields"][k] for c in cs) for k in cs[0]["yields"]}
        n = sum(c["population"] for c in cs)
        return {"population": n, "gdp": y["gold"], "gdp_year": gdp_year, "gdp_pc": round(y["gold"] / n),
                "employed": sum(c["employed"] for c in cs), "yields": y, "births": sum(c["births"] for c in cs),
                "deaths": sum(c["deaths"] for c in cs), "foreign": sum(c["foreign"] for c in cs),
                "comuni": sum(c["comuni_count"] for c in cs), "cities": len(cs), "regions": len({c["reg"] for c in cs}),
                "life_expect": round(sum(c["life_expect"] * c["population"] for c in cs) / n, 1), "pop_year": pop_year.get(iso)}
    sets = {iso: [c for c in cities if c["country"] == iso] for iso in ORDER}
    LABELS = ("name", "native", "city", "cities", "metro", "region", "municipality")
    regs = []
    for code, r in regions.items():
        cs = [c for c in cities if c["reg"] == code]
        regs.append({"code": code, "country": r["country"], "name": r["name"], "group": r["group"], "population": sum(c["population"] for c in cs),
                     "gdp": sum(c["gdp"] for c in cs), "cities": len(cs)})
    jdump({"vintage": "2021-2026, see the Almanac", "gdp_vintage": f"Eurostat regional accounts, {gdp_year}",
           "nation": total(cities, "ALL"),
           "countries": {iso: {**{k: COUNTRIES[iso][k] for k in LABELS}, **total(sets[iso], iso)} for iso in ORDER}, "regions": regs},
          os.path.join(DATA, "nation.json"))

    # ------------------------------------------------------------ 25 km hexes
    cells = np.nonzero(owner >= 0)[0].tolist()
    in_cell = defaultdict(list)
    for m in muni:
        in_cell[m["cell"]].append(m)
    cpop = {c: sum(m["pop"] for m in in_cell[c]) for c in cells}
    carea = {c: sum(m["area"] for m in in_cell[c]) for c in cells}
    f = np.arange(len(fowner))
    flon, flat = to_lonlat((f % FCOLS) * FPW + np.where((f // FCOLS) % 2 == 1, FPW / 2, 0), (f // FCOLS) * FPH)
    ft, fr_ = climate.at(flon, flat)
    members = defaultdict(list)
    for j in np.nonzero(fowner >= 0)[0]:
        members[int(parent[j])].append(int(j))

    def rate(field):
        """people-weighted mean of the provinces' rate over the hex's municipalities"""
        out = {}
        for c in cells:
            num = den = 0
            for m in in_cell[c]:
                v = cities[m["prov"]][field]
                w = m["pop"] or 1e-6
                if v is not None:
                    num, den = num + v * w, den + w
            out[c] = num / den if den else None
        return out

    def median(c):
        ages = defaultdict(int)
        for m in in_cell[c]:
            for a, x, y in posas.get(m["id"], {}).get("ages", ()):
                ages[a] += x + y
        tot, cum = sum(ages.values()), 0
        for a in sorted(ages):
            if cum + ages[a] >= tot / 2:
                return a + (tot / 2 - cum) / ages[a]      # interpolated inside the year, as Eurostat does
            cum += ages[a]

    def local(c, it, field):
        """comune detail in Italy, province value elsewhere"""
        return it(c) if cities[owner[c]]["country"] == "IT" and cpop[c] else field[c]
    ages, fors, nats = rate("median_age"), rate("foreign_pct"), rate("nat_growth")
    herit = jload(os.path.join(BUILD, "heritage.json")) if os.path.exists(os.path.join(BUILD, "heritage.json")) else {}
    ha = {c: rast[c]["land_km2"] for c in cells}
    regarea = defaultdict(float)
    for c in cities:
        regarea[c["reg"]] += c["area_km2"]
    V = {
        "density": {c: cpop[c] / carea[c] for c in cells},
        "age": {c: local(c, median, ages) for c in cells},
        "foreign": {c: local(c, lambda c: sum(foreign.get(m["id"], 0) for m in in_cell[c]) / cpop[c] * 100, fors) for c in cells},
        "nat_growth": {c: local(c, lambda c: sum(demo.get(m["id"], {}).get("nat_bal", 0) for m in in_cell[c]) / cpop[c] * 1000, nats) for c in cells},
        "built": {c: rast[c]["built_pct"] for c in cells}, "elevation": {c: rast[c]["elev"] for c in cells},
        "relief": {c: rast[c]["sd"] for c in cells}, "quakes": {c: quakes.get(c, {}).get("energy_log", 0) for c in cells},
        "beds": {c: v / 10 for c, v in rate("hospital_beds_pc").items()},
        "climate": {c: float(ft[members[c]].mean()) for c in cells}, "rain": {c: float(fr_[members[c]].mean()) for c in cells},
        "heritage": {c: herit.get(str(c), 0) / ha[c] * 100 for c in cells},
        "attention": {c: att["views"].get(provs[owner[c]]["code"]) for c in cells},
        "photos": {c: att["photos"].get(provs[owner[c]]["code"]) for c in cells},
        "biodiversity": {c: (att["gbif"][provs[owner[c]]["reg"]] or 0) / regarea[provs[owner[c]]["reg"]] for c in cells},
    }
    for lid, field in (("unemployment", "unemployment"), ("gdp_pc", "gdp_pc"), ("income", "income_pps"), ("tourism", "tourism_pc"),
                       ("life_expect", "life_expect"), ("researchers", "researchers_share"), ("students", "students_pc"), ("vehicles", "cars_pc"),
                       ("industry", "industry_share"), ("internet", "internet_share")):
        V[lid] = rate(field)
    old = {l["id"]: l for l in jload(os.path.join(RAW, "it", "site_snapshot", "lenses.json"))["lenses"]}
    text = jload(os.path.join(os.path.dirname(os.path.abspath(__file__)), "lens_text.json"))
    lenses = []
    for lid in LENS_ORDER:
        d = {k: v for k, v in old[lid].items() if k != "values"}
        d.update(text[lid])
        nd = {"density": 0, "gdp_pc": 0, "income": 0, "elevation": 0, "relief": 0, "rain": 0, "attention": 0, "photos": 0, "vehicles": 2, "built": 2, "quakes": 2,
              "life_expect": 2, "nat_growth": 2}.get(lid, 1)
        vals = [V[lid][c] for c in cells]
        d["values"] = [None if v is None else (round(v, nd) if nd else (round(v) if abs(v) >= 10 else round(v, 1))) for v in vals]
        lenses.append(d)
    jdump({"vintage": "2021-2026", "cells": cells, "groups": jload(os.path.join(RAW, "it", "site_snapshot", "lenses.json"))["groups"],
           "lenses": lenses}, os.path.join(DATA, "lenses.json"))

    # ------------------------------------------------------------ world.json
    tables = jload(os.path.join(os.path.dirname(os.path.abspath(__file__)), "world_tables.json"))
    A = lambda: [0] * NCELLS
    w = {"version": 2, "width": WIDTH, "height": HEIGHT, "margin": 0, "grid": {"cols": COLS, "rows": ROWS, "radius": R}, "cover": A(), "elev": A(),
         "elev_max": A(), "water": geo["water"], "relief": A(), "owner": owner.tolist(), "land_frac": A(), "quake_energy": A(), "quake_max": A(),
         "cellPop": A(), "cellDensity": A(),
         "states": [{"code": r["code"], "country": r["country"], "name": r["name"], "group": r["group"]} for r in regions.values()],
         "counties": [{k: p[k] for k in ("code", "country", "name", "sigla", "nuts2", "reg", "tipo")} for p in provs], "tables": tables}
    full = math.sqrt(3) * 1.5 * R * R
    for c in cells:
        e = rast[c]
        w["cover"][c] = int(np.bincount(hd["cover"][members[c]]).argmax())
        w["elev"][c], w["elev_max"][c] = round(e["elev"]), e["emax"]
        w["relief"][c] = 3 if e["emax"] >= 2400 else 2 if e["sd"] >= 260 or e["elev"] >= 1500 else 1 if e["sd"] >= 85 else 0
        w["land_frac"][c] = round(min(1, e["land_km2"] / full), 2)
        w["quake_energy"][c], w["quake_max"][c] = quakes.get(c, {}).get("energy_log", 0), quakes.get(c, {}).get("max_mag", 0)
        w["cellPop"][c], w["cellDensity"][c] = cpop[c], round(cpop[c] / carea[c], 1)
    prev = os.path.join(DATA, "world.json")
    jdump(w, prev)

    for l in lenses:
        by = {iso: [v for c, v in zip(cells, l["values"]) if cities[owner[c]]["country"] == iso and v is not None] for iso in ORDER}
        print(f"  {l['id']:13s}", "  ".join(f"{i} {min(v):g}..{max(v):g} ({len(v)})" if v else f"{i} -" for i, v in by.items()))
    for iso in ORDER:
        t = total(sets[iso], iso)
        print(iso, f"pop {t['population']:,} gdp {t['gdp'] / 1e9:,.0f} bn, per head {t['gdp_pc']:,}")


if __name__ == "__main__":
    main()

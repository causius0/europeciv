#!/usr/bin/env python3
"""Parameterized Eurostat bulk puller with geo batching (<=80 codes/request).

Reads raw/shared/eurostat/geo_codelist.json, keeps one country's current NUTS codes without its
overseas territories (cfg.COUNTRIES[..]["exclude"]), batches geo queries <= 80 codes,
and writes raw/<iso2>/eurostat_<pid>/slice.csv + slice.csv.meta.json.

Usage:
  python3 tools/eurostat.py <iso2> [pid1 pid2 ...]
"""
from __future__ import annotations

import concurrent.futures
import csv
import datetime
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from cfg import COUNTRIES, RAW, SHARED, atomic_write_json, excluded

BASE = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/"
MAX_GEO_BATCH = 80
UA = "europeciv/1.0 (open-data strategy map; static site)"

PULLS = [
    ("nama_10r_2gdp",      "nama_10r_2gdp",      {"unit": ["MIO_EUR"]}, "GDP by NUTS2, million euro (current prices)"),
    ("nama_10r_2gdp_pc",   "nama_10r_2gdp",      {"unit": ["EUR_HAB"]}, "GDP per inhabitant NUTS2"),
    ("sdg_08_10",          "sdg_08_10",          {"unit": ["CLV20_EUR_HAB"]}, "Real GDP per capita NUTS2 (chained 2020)"),
    ("nama_10r_3gdp",      "nama_10r_3gdp",      {"unit": ["MIO_EUR"]}, "GDP NUTS3, million euro"),
    ("lfst_r_lfe2en2",     "lfst_r_lfe2en2",     {"unit": ["THS_PER"], "sex": ["T"], "age": ["Y_GE15"], "nace_r2": ["TOTAL", "A", "B-E", "C", "F", "G-I", "J", "K-N", "M_N", "O-Q", "R-U"]}, "Employment by macro-sector NUTS2 (thousand persons)"),
    ("nama_10r_2emhrw",    "nama_10r_2emhrw",    {"unit": ["THS"], "nace_r2": ["TOTAL", "A", "B-E", "C", "F", "G-I", "J", "K-N", "M_N", "O-Q", "R-U"], "wstatus": ["EMP"]}, "Employment/hours by macro-sector NUTS2"),
    ("demo_r_pjangrp3",    "demo_r_pjangrp3",    {"sex": ["T"], "age": ["TOTAL"]}, "Population NUTS3 by year, total"),
    ("demo_r_pjangrp3_age","demo_r_pjangrp3",    {"sex": ["T"], "age": ["Y_GE85", "Y80-84", "Y75-79", "Y65-69", "Y_LT5"]}, "Population NUTS3 by selected ages"),
    ("demo_r_pjanind3",    "demo_r_pjanind3",    {"indic_de": ["MEDAGEPOP", "MMEDAGEPOP", "FMEDAGEPOP", "DEPRATIO1", "OLDDEP1", "YOUNGDEP1", "PC_Y65_MAX", "PC_Y0_14", "PC_Y20_64"], "unit": ["YR", "PC"]}, "Population structure indicators NUTS3"),
    ("demo_r_d3dens",      "demo_r_d3dens",      {}, "Population density NUTS3"),
    ("lfst_r_lfu3rt",      "lfst_r_lfu3rt",      {"sex": ["T"], "age": ["Y_GE15"], "unit": ["PC"]}, "Unemployment rate 15+ NUTS3"),
    ("tgs00007",           "tgs00007",           {"sex": ["T"], "age": ["Y15-64"], "unit": ["PC"]}, "Employment rate 15-64 NUTS2"),
    ("tgs00036",           "tgs00036",           {"unit": ["MIO_PPS_EU27_2020"], "na_item": ["B5N"], "direct": ["BAL"]}, "Disposable income NUTS2 (million PPS)"),
    ("tour_occ_nin2",      "tour_occ_nin2",      {"unit": ["NR"], "c_resid": ["FOR", "DOM", "TOTAL"], "nace_r2": ["I551-I553"]}, "Tourist nights spent NUTS2"),
    ("tgs00077",           "tgs00077",           {"tra_meas": ["PAS_CRD"], "unit": ["THS_PAS"]}, "Air passengers carried NUTS2"),
    ("tgs00078",           "tgs00078",           {"tra_meas": ["FRM_LD_NLD"], "unit": ["THS_T"]}, "Air freight loaded+unloaded NUTS2"),
    ("tgs00064",           "tgs00064",           {"unit": ["P_HTHAB"]}, "Hospital beds per 100k NUTS2"),
    ("hlth_rs_prshp1",     "hlth_rs_prshp1",     {"unit": ["HC_HTHAB"]}, "Health professionals per 100k NUTS2"),
    ("rd_e_gerdreg",       "rd_e_gerdreg",       {"unit": ["MIO_EUR"], "sectperf": ["TOTAL"]}, "R&D expenditure NUTS2"),
    ("rd_p_persreg",       "rd_p_persreg",       {"sex": ["T"], "sectperf": ["TOTAL"], "prof_pos": ["TOTAL"]}, "R&D personnel NUTS2"),
    ("tgs00043",           "tgs00043",           {"prof_pos": ["RSE"], "sex": ["T"], "sectperf": ["TOTAL"], "unit": ["PC_EMP_FTE"]}, "Researchers share NUTS2"),
    ("educ_uoe_enra02",    "educ_uoe_enra02",    {"unit": ["NR"], "age": ["TOTAL"], "sex": ["T"], "isced11": ["ED6", "ED7", "ED8"]}, "University students NUTS2 (bachelor+master+PhD)"),
    ("edat_lfse_30",       "edat_lfse_30",       {"unit": ["PC"], "sex": ["T"], "age": ["Y18-24"], "wstatus": ["POP"], "deg_urb": ["TOTAL"]}, "Early leavers 18-24 NUTS2"),
    ("env_air_gge",        "env_air_gge",        {"unit": ["THS_T"], "airpol": ["GHG"], "src_crf": ["TOTXMEMO"]}, "GHG emissions NUTS2"),
    ("env_wasmun",         "env_wasmun",         {"unit": ["KG_HAB"], "wst_oper": ["GEN"]}, "Municipal waste generated NUTS2 (kg/capita)"),
    ("tran_r_vehst",       "tran_r_vehst",       {"vehicle": ["CAR", "MOTO", "TOT_X_TM"], "unit": ["NR"]}, "Road vehicles NUTS2"),
    ("gov_10a_exp",        "gov_10a_exp",        {"unit": ["MIO_EUR"], "sector": ["S13"], "cofog99": ["TOTAL"]}, "Government expenditure NUTS2"),
    ("demo_r_births",      "demo_r_births",      {"unit": ["NR"]}, "Births NUTS3 by year"),
    ("demo_r_magec",       "demo_r_magec",       {"unit": ["NR"], "sex": ["T"], "age": ["TOTAL"]}, "Deaths NUTS3 by year"),
    ("demo_r_gind3",       "demo_r_gind3",       {}, "Demographic balance & crude rates NUTS3"),
    ("demo_r_d3area",      "demo_r_d3area",      {"unit": ["KM2"]}, "Land area NUTS3"),
    ("tgs00096",           "tgs00096",           {"sex": ["T"]}, "Life expectancy by NUTS2"),
    ("demo_r_mlifexp",     "demo_r_mlifexp",     {"sex": ["T"], "age": ["Y_LT1"]}, "Life expectancy at birth NUTS2"),
    ("tgs00050",           "tgs00050",           {"unit": ["PC_IND"], "indic_is": ["I_IUSE"]}, "Internet use frequency NUTS2"),
    ("tgs00052",           "tgs00052",           {"unit": ["PC_IND"], "indic_is": ["I_BLT12"]}, "Online purchases NUTS2"),
    ("tgs00111",           "tgs00111",           {"unit": ["NR"], "nace_r2": ["I551-I553"], "c_resid": ["TOTAL"]}, "Nights spent NUTS2 by residence"),
    ("tgs00112",           "tgs00112",           {"unit": ["NR"], "nace_r2": ["I551-I553"]}, "Tourist accommodation beds NUTS2"),
    ("nama_10r_3empers",   "nama_10r_3empers",   {"unit": ["THS"], "wstatus": ["EMP"]}, "Employment by macro-sector NUTS3 (thousand persons, workplace)"),
    ("tour_occ_nin3",      "tour_occ_nin3",      {"unit": ["NR"], "c_resid": ["TOTAL"], "nace_r2": ["I551-I553"]}, "Tourist nights spent NUTS3"),
    ("educ_uoe_enra11",    "educ_uoe_enra11",    {"unit": ["NR"], "sex": ["T"], "isced11": ["ED5", "ED6", "ED7", "ED8"]}, "Tertiary students NUTS2"),
    ("cens_21ctz_r3",      "cens_21ctz_r3",      {"age": ["TOTAL"], "citizen": ["TOTAL", "NAT", "FOR", "FOR_STLS", "STLS", "UNK"]}, "Population by citizenship NUTS3, census 2021"),
]


def geo_codes(iso2_u: str) -> list[str]:
    with open(os.path.join(SHARED, "eurostat", "geo_codelist.json"), encoding="utf-8") as f:
        d = json.load(f)
    labels = d["category"].get("label", {})
    bad = (
        "NUTS 2006", "NUTS 2010", "NUTS 2013", "NUTS 2016",
        "Extra-Regio", "Not regionalised", "not allocated",
        f"{iso2_u}_CAP", f"{iso2_u}_DEL",
    )
    out = []
    for c in d["category"]["index"]:
        if not c.startswith(iso2_u):
            continue
        if excluded(c, iso2_u):
            continue
        if c != iso2_u and len(c) not in (3, 4, 5):
            continue
        lbl = labels.get(c, "")
        if any(b in lbl for b in bad):
            continue
        # Exclude ZZ extra-regio codes
        if len(c) >= 3 and c[2] == "Z":
            continue
        # Valid NUTS chars: alphanumeric only (no underscores)
        if not c.isalnum():
            continue
        out.append(c)
    return sorted(set(out), key=lambda s: (len(s), s))


def api_get(url: str, tries: int = 3) -> dict:
    last_err = ""
    for a in range(tries):
        r = subprocess.run(
            ["curl", "-4", "-sS", "-L", "--fail", "-m", "180", "-A", UA, url],
            capture_output=True, text=True,
        )
        if r.returncode == 0 and r.stdout.strip().startswith("{"):
            try:
                return json.loads(r.stdout)
            except json.JSONDecodeError as e:
                last_err = str(e)
        else:
            last_err = (r.stderr or r.stdout or "")[:160]
        time.sleep(1.5 + 2.0 * a)
    raise RuntimeError(f"eurostat fetch failed after {tries}: {url[:160]} ({last_err})")


def _decode_jsonstat(d: dict) -> tuple[list[str], list[list]]:
    ids, sizes = d["id"], d["size"]
    dd = d["dimension"]
    vals = d.get("value", {})
    code_of = []
    for ax, did in enumerate(ids):
        cats = dd[did]["category"]
        idx = cats["index"]
        inv = [None] * sizes[ax]
        if isinstance(idx, dict):
            for c, p in idx.items():
                if p < sizes[ax]:
                    inv[p] = c
        elif isinstance(idx, list):
            for p, c in enumerate(idx):
                if p < sizes[ax]:
                    inv[p] = c
        code_of.append(inv)
    rows = []
    for k_str in sorted(vals.keys(), key=int):
        k = int(k_str)
        rem = k
        coords = [0] * len(ids)
        for ax in range(len(ids) - 1, -1, -1):
            coords[ax] = rem % sizes[ax]
            rem //= sizes[ax]
        rows.append([code_of[ax][coords[ax]] for ax in range(len(ids))] + [vals[k_str]])
    return ids, rows


def _probe_dims(ds: str, filters: dict, sample_geos: list[str]) -> list[str]:
    for with_time in (True, False):
        probe = {"format": "JSON", "lang": "EN", "geo": sample_geos}
        if with_time:
            probe["sinceTimePeriod"] = "2020"
        for k, v in filters.items():
            probe[k] = v
        u = BASE + ds + "?" + urllib.parse.urlencode(probe, doseq=True)
        try:
            d0 = api_get(u, tries=2)
            return d0["id"]
        except RuntimeError:
            continue
    # Minimal unfiltered probe on dataset
    u = BASE + ds + "?" + urllib.parse.urlencode({"format": "JSON", "lang": "EN", "geo": sample_geos[:2]}, doseq=True)
    d0 = api_get(u, tries=2)
    return d0["id"]


def pull(iso2_u: str, codes: list[str], pid: str, ds: str, filters: dict, note: str, force: bool = False) -> str:
    outdir = os.path.join(RAW, iso2_u.lower(), f"eurostat_{pid}")
    os.makedirs(outdir, exist_ok=True)
    dest = os.path.join(outdir, "slice.csv")
    if not force and os.path.exists(dest + ".meta.json") and os.path.exists(dest) and os.path.getsize(dest) > 0:
        return f"cached {pid}"

    # Choose representative probe geos: country + first NUTS2 + first NUTS3
    sample_geos = [c for c in codes if c == iso2_u][:1]
    sample_geos += [c for c in codes if len(c) == 4][:2]
    sample_geos += [c for c in codes if len(c) == 5][:2]

    filt = dict(filters)
    try:
        dim_ids = _probe_dims(ds, filt, sample_geos)
    except RuntimeError:
        # Retry dropping filters if filter value wasn't valid for dataset
        dim_ids = _probe_dims(ds, {}, sample_geos)

    unknown = [f for f in filt if f not in dim_ids]
    for f in unknown:
        filt.pop(f, None)

    batches = [codes[i:i + MAX_GEO_BATCH] for i in range(0, len(codes), MAX_GEO_BATCH)]
    all_rows: list[list] = []
    header_ids: list[str] | None = None
    first_url = ""

    for batch in batches:
        params = {"format": "JSON", "lang": "EN", "sinceTimePeriod": "2015"}
        for k, v in filt.items():
            params[k] = v
        params["geo"] = batch
        u = BASE + ds + "?" + urllib.parse.urlencode(params, doseq=True)
        if not first_url:
            first_url = u
        try:
            d = api_get(u, tries=3)
        except RuntimeError:
            # Some datasets return 400 when a filter value doesn't exist; skip batch or retry once without extra filters
            continue
        ids, rows = _decode_jsonstat(d)
        if header_ids is None:
            header_ids = ids
        if ids == header_ids:
            all_rows.extend(rows)

    if header_ids is None:
        raise RuntimeError(f"no data returned for {pid} ({ds})")

    tmp = dest + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as out:
        w = csv.writer(out)
        w.writerow(header_ids + ["value"])
        w.writerows(all_rows)
    os.replace(tmp, dest)

    b = os.path.getsize(dest)
    h = hashlib.sha256(open(dest, "rb").read()).hexdigest()
    atomic_write_json(dest + ".meta.json", {
        "dataset": ds,
        "country": iso2_u.lower(),
        "note": note,
        "url": first_url[:600],
        "batches": len(batches),
        "geo_count": len(codes),
        "retrieved": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "bytes": b,
        "sha256": h,
        "obs": len(all_rows),
        "dims": header_ids,
    }, compact=False)
    return f"ok {pid}: {b:,} B, {len(all_rows):,} obs ({len(batches)} batch)"


def run(iso2: str, only: list[str] | None = None, force: bool = False, workers: int = 4) -> None:
    iso2_u = iso2.upper()
    assert iso2_u in COUNTRIES, iso2
    codes = geo_codes(iso2_u)
    print(f"[eurostat:{iso2_u}] {len(codes)} geo codes (batches of <= {MAX_GEO_BATCH})")

    jobs = [p for p in PULLS if not only or p[0] in only]
    ok = fail = 0

    def _task(item):
        pid, ds, filt, note = item
        return pid, pull(iso2_u, codes, pid, ds, filt, note, force=force)

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(_task, item): item[0] for item in jobs}
        for fut in concurrent.futures.as_completed(futs):
            pid = futs[fut]
            try:
                _, msg = fut.result()
                print(f"  {msg}")
                ok += 1
            except Exception as e:
                print(f"  FAIL {pid}: {e}")
                fail += 1
    print(f"[eurostat:{iso2_u}] done: {ok} ok, {fail} failed")


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 tools/eurostat.py <iso2> [--force] [pid1 pid2 ...]", file=sys.stderr)
        sys.exit(1)
    iso2 = sys.argv[1]
    args = sys.argv[2:]
    force = "--force" in args
    only = [a for a in args if not a.startswith("-")]
    run(iso2, only=only or None, force=force)


if __name__ == "__main__":
    main()

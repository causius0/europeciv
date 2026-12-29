#!/usr/bin/env python3
"""Italy ISTAT adapter: shapefiles (UTM32N), POSAS, STRASA, P02, and TVM life tables.

Supports both the new single national zips (POSAS_2026_it_Comuni.zip,
STRASA_2026_it_Comuni.zip, P2_2025_it_Comuni.zip, datiprovincialicompleti2024.zip)
and legacy per-province zips under raw/it/ (with fallback to legacy raw/).
"""
from __future__ import annotations

import csv
import glob
import io
import math
import os
import zipfile

import shapefile

from cfg import to_km
from nuts_map import SIGLA_TO_NUTS3, nuts2_of

# UTM zone 32N -> WGS84 lat/lon constants
_A = 6378137.0
_F = 1.0 / 298.257223563
_E2 = _F * (2.0 - _F)
_K0 = 0.9996
_LON_MERID = 9.0
_FE = 500000.0

# comuni merged after the 2024 limits: new code -> old codes, largest first (its polygon carries the merged comune's people)
MERGED = {"028108": ("028022", "028098"), "025075": ("025070", "025002"), "024128": ("024103", "024044")}


def merged(table: dict) -> dict:
    """file the merged comuni's rows under the polygon that stands for them"""
    for new, (main, *_rest) in MERGED.items():
        if new in table:
            table[main] = table.pop(new)
    return table


_RIP = {1: "Nord-ovest", 2: "Nord-est", 3: "Centro", 4: "Sud", 5: "Isole"}


def utm32n_to_ll(x: float, y: float) -> tuple[float, float]:
    e1 = (1.0 - math.sqrt(1.0 - _E2)) / (1.0 + math.sqrt(1.0 - _E2))
    m = y / _K0
    mu = m / (_A * (1.0 - _E2 / 4.0 - 3.0 * _E2 ** 2 / 64.0 - 5.0 * _E2 ** 3 / 256.0))
    phi1 = (
        mu
        + (3.0 * e1 / 2.0 - 27.0 * e1 ** 3 / 32.0) * math.sin(2.0 * mu)
        + (21.0 * e1 ** 2 / 16.0 - 55.0 * e1 ** 4 / 32.0) * math.sin(4.0 * mu)
        + (151.0 * e1 ** 3 / 96.0) * math.sin(6.0 * mu)
        + (1097.0 * e1 ** 4 / 512.0) * math.sin(8.0 * mu)
    )
    sin_p = math.sin(phi1)
    n1 = _A / math.sqrt(1.0 - _E2 * sin_p ** 2)
    r1 = _A * (1.0 - _E2) / (1.0 - _E2 * sin_p ** 2) ** 1.5
    t1 = math.tan(phi1) ** 2
    c1 = _E2 / (1.0 - _E2) * math.cos(phi1) ** 2
    d = (x - _FE) / (n1 * _K0)
    lat = phi1 - (n1 * t1 / r1) * (
        d ** 2 / 2.0
        - (5.0 + 3.0 * t1 + 10.0 * c1 - 4.0 * c1 ** 2 - 9.0 * _E2) * d ** 4 / 24.0
        + (61.0 + 90.0 * t1 + 298.0 * c1 + 45.0 * t1 ** 2 - 252.0 * _E2 - 3.0 * c1 ** 2) * d ** 6 / 720.0
    )
    lon = math.radians(_LON_MERID) + (
        d
        - (1.0 + 2.0 * t1 + c1) * d ** 3 / 6.0
        + (5.0 - 2.0 * c1 + 28.0 * t1 - 3.0 * c1 ** 2 + 8.0 * t1 ** 2 + 24.0 * t1 * c1) * d ** 5 / 120.0
    ) / math.cos(phi1)
    return math.degrees(lat), math.degrees(lon)


def _poly_area_km2(rings_utm: list[list[tuple[float, float]]]) -> float:
    tot = 0.0
    for ring in rings_utm:
        n = len(ring)
        if n < 3:
            continue
        s = 0.0
        for i in range(n):
            x1, y1 = ring[i]
            x2, y2 = ring[(i + 1) % n]
            s += x1 * y2 - x2 * y1
        tot += s / 2.0
    return abs(tot) / 1e6


def _ring_centroid(ring: list[tuple[float, float]]) -> tuple[float, float]:
    n = len(ring)
    if n == 0:
        return 0.0, 0.0
    a = 0.0
    cx = 0.0
    cy = 0.0
    for i in range(n):
        x0, y0 = ring[i]
        x1, y1 = ring[(i + 1) % n]
        cross = x0 * y1 - x1 * y0
        a += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    if abs(a) > 1e-6:
        return cx / (3.0 * a), cy / (3.0 * a)
    return sum(p[0] for p in ring) / n, sum(p[1] for p in ring) / n


def _find_istat_dir(paths: dict[str, str], subpath: str) -> str | None:
    for base in (paths["raw_country"], paths["raw"]):
        cand = os.path.join(base, subpath)
        if os.path.exists(cand):
            return cand
    return None


def build_geo_base(paths: dict[str, str]) -> dict:
    """ISTAT 2024 limits: comuni, provinces and regions on the unified projection."""
    base_dir = _find_istat_dir(paths, "istat_limits_2024/Limiti01012024_g")
    if not base_dir:
        raise FileNotFoundError("ISTAT Limiti01012024_g not found in raw/it/ or raw/")

    shpcom = os.path.join(base_dir, "Com01012024_g", "Com01012024_g_WGS84.shp")
    shpprov = os.path.join(base_dir, "ProvCM01012024_g", "ProvCM01012024_g_WGS84.shp")
    shpreg = os.path.join(base_dir, "Reg01012024_g", "Reg01012024_g_WGS84.shp")

    r = shapefile.Reader(shpcom)
    fields = [f[0] for f in r.fields[1:]]
    comuni = []
    for sr in r.iterShapeRecords():
        rec = dict(zip(fields, list(sr.record)))
        shp = sr.shape
        pts = shp.points
        parts = [pts[s:e] for s, e in zip(shp.parts, list(shp.parts[1:]) + [len(pts)])]
        best = max(
            parts,
            key=lambda p: abs(
                sum(p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1] for i in range(len(p)))
            ),
        )
        cx_u, cy_u = _ring_centroid(best)
        lat, lon = utm32n_to_ll(cx_u, cy_u)
        x, y = to_km(lon, lat)
        area = _poly_area_km2(parts)
        comuni.append({
            "pro_com": str(rec["PRO_COM_T"]).zfill(6),
            "name": rec["COMUNE"],
            "prov_code": str(rec["COD_UTS"]),
            "reg_code": str(rec["COD_REG"]),
            "lon": round(lon, 4),
            "lat": round(lat, 4),
            "x": round(x, 1),
            "y": round(y, 1),
            "area_km2": round(area, 2),
        })

    rr = shapefile.Reader(shpreg)
    rf = [f[0] for f in rr.fields[1:]]
    regs = {}
    for sr in rr.iterShapeRecords():
        rec = dict(zip(rf, list(sr.record)))
        rc = str(rec["COD_REG"])
        regs[rc] = {
            "code": rc,
            "name": rec["DEN_REG"],
            "ripartizione": _RIP.get(rec["COD_RIP"], ""),
        }

    rp = shapefile.Reader(shpprov)
    pf = [f[0] for f in rp.fields[1:]]
    provs = []
    for sr in rp.iterShapeRecords():
        rec = dict(zip(pf, list(sr.record)))
        sigla = rec.get("SIGLA") or ""
        n3 = SIGLA_TO_NUTS3.get(sigla)
        rc = str(rec["COD_REG"])
        provs.append({
            "code": str(rec["COD_UTS"]),
            "name": rec["DEN_UTS"],
            "sigla": sigla,
            "tipo": rec["TIPO_UTS"],
            "reg": rc,
            "reg_name": regs[rc]["name"],
            "nuts3": n3,
            "nuts2": nuts2_of(n3) if n3 else None,
            "metropoli": rec["TIPO_UTS"] == "Città metropolitana",
        })

    print(f"[it_istat] comuni={len(comuni)} provs={len(provs)} regs={len(regs)}")
    return {"comuni": comuni, "provincie": provs, "regioni": list(regs.values())}


def _find_zips(paths: dict[str, str], rel_glob: str, national_rel: str) -> list[str]:
    """Prefer national zip in raw/it/ or raw/, else legacy per-province zips."""
    for base in (paths["raw_country"], paths["raw"]):
        nat = os.path.join(base, national_rel)
        if os.path.exists(nat) and os.path.getsize(nat) > 0:
            return [nat]
    for base in (paths["raw_country"], paths["raw"]):
        found = sorted(glob.glob(os.path.join(base, rel_glob)))
        if found:
            return found
    return []


def _parse_int(val: str) -> int:
    s = (val or "").strip().replace(".", "")
    if not s:
        return 0
    return int(s)


def load_posas(paths: dict[str, str], known_codes: set[str]) -> tuple[dict, int]:
    """Read POSAS single-year age population per comune.

    Handles both national 20-col POSAS_2026_it_Comuni.zip and legacy 6-col per-province zips.
    Returns (pop_dict, pop_nat) where pop_dict[pro_com] = {pop, ages: [(age, m, f)], name}.
    """
    zips = _find_zips(paths, "istat_demo/POSAS_2026_it_*.zip", "istat_demo/POSAS_2026_it_Comuni.zip")
    pop: dict[str, dict] = {}
    seen: set[str] = set()
    pop_nat = 0

    for zp in zips:
        try:
            with zipfile.ZipFile(zp) as z:
                csv_name = next((n for n in z.namelist() if n.lower().endswith(".csv")), z.namelist()[0])
                with z.open(csv_name) as fh:
                    rows = csv.reader(io.TextIOWrapper(fh, encoding="utf-8-sig"), delimiter=";")
                    first = next(rows, None)
                    if first is None:
                        continue
                    # Detect whether line 0 is a title line or header line
                    if len(first) <= 2 or "Codice" not in first[0]:
                        header = next(rows, None)
                    else:
                        header = first
                    if not header:
                        continue
                    hmap = {h.strip(): i for i, h in enumerate(header)}
                    i_code = hmap.get("Codice comune", 0)
                    i_name = hmap.get("Comune", 1)
                    i_age = hmap.get("Età", 2)
                    if "Totale maschi" in hmap and "Totale femmine" in hmap:
                        i_m = hmap["Totale maschi"]
                        i_f = hmap["Totale femmine"]
                    else:
                        i_m = hmap.get("Maschi", 3)
                        i_f = hmap.get("Femmine", 4)
                    min_cols = max(i_code, i_name, i_age, i_m, i_f) + 1

                    cur: dict[str, list[tuple[int, int, int]]] = {}
                    names_cur: dict[str, str] = {}
                    for row in rows:
                        if len(row) < min_cols:
                            continue
                        code = row[i_code].strip().zfill(6)
                        if code not in known_codes:
                            continue
                        try:
                            age = int(row[i_age].strip())
                            m = _parse_int(row[i_m])
                            f = _parse_int(row[i_f])
                        except ValueError:
                            continue
                        if age >= 900:
                            continue
                        cur.setdefault(code, []).append((age, m, f))
                        names_cur[code] = row[i_name].strip()

                    for code, ages_list in cur.items():
                        if code in seen:
                            continue
                        seen.add(code)
                        tot = sum(m + f for _, m, f in ages_list)
                        pop[code] = {"pop": tot, "ages": ages_list, "name": names_cur[code]}
                        pop_nat += tot
        except Exception as e:
            print(f"[it_istat] POSAS skip {zp}: {e}")

    print(f"[it_istat] POSAS: {len(pop)} comuni, {pop_nat:,} residents ({len(zips)} zip)")
    return pop, pop_nat


def load_strasa(paths: dict[str, str], known_codes: set[str]) -> dict[str, int]:
    """Read STRASA foreign residents per comune."""
    zips = _find_zips(paths, "istat_str/STRASA_*.zip", "istat_str/STRASA_2026_it_Comuni.zip")
    foreign: dict[str, int] = {}
    seen: set[str] = set()

    for zp in zips:
        try:
            with zipfile.ZipFile(zp) as z:
                csv_name = next((n for n in z.namelist() if n.lower().endswith(".csv")), z.namelist()[0])
                with z.open(csv_name) as fh:
                    rows = csv.reader(io.TextIOWrapper(fh, encoding="utf-8-sig"), delimiter=";")
                    first = next(rows, None)
                    if first is None:
                        continue
                    header = next(rows, None) if (len(first) <= 2 or "Codice" not in first[0]) else first
                    if not header:
                        continue
                    hmap = {h.strip(): i for i, h in enumerate(header)}
                    i_code = hmap.get("Codice comune", 0)
                    i_age = hmap.get("Età", 2)
                    i_m = hmap.get("Totale maschi", hmap.get("Maschi", 3))
                    i_f = hmap.get("Totale femmine", hmap.get("Femmine", 4))
                    min_cols = max(i_code, i_age, i_m, i_f) + 1

                    cur: dict[str, int] = {}
                    for row in rows:
                        if len(row) < min_cols:
                            continue
                        code = row[i_code].strip().zfill(6)
                        if code not in known_codes:
                            continue
                        try:
                            age = int(row[i_age].strip())
                            tot = _parse_int(row[i_m]) + _parse_int(row[i_f])
                        except ValueError:
                            continue
                        if age >= 900:
                            continue
                        cur[code] = cur.get(code, 0) + tot

                    for code, tot in cur.items():
                        if code in seen:
                            continue
                        seen.add(code)
                        foreign[code] = tot
        except Exception as e:
            print(f"[it_istat] STRASA skip {zp}: {e}")

    print(f"[it_istat] STRASA: {len(foreign)} comuni, {sum(foreign.values()):,} foreign ({len(zips)} zip)")
    return foreign


def load_p2(paths: dict[str, str], known_codes: set[str]) -> dict[str, dict]:
    """Read P02 demographic balance (births, deaths, migration) per comune."""
    zips = _find_zips(paths, "istat_demo/p2/P2_*.zip", "istat_demo/p2/P2_2025_it_Comuni.zip")
    demo: dict[str, dict] = {}

    for zp in zips:
        try:
            with zipfile.ZipFile(zp) as z:
                csv_name = next((n for n in z.namelist() if n.lower().endswith(".csv")), z.namelist()[0])
                with z.open(csv_name) as fh:
                    rows = csv.reader(io.TextIOWrapper(fh, encoding="utf-8-sig"), delimiter=";")
                    first = next(rows, None)
                    if first is None:
                        continue
                    header = next(rows, None) if (len(first) <= 2 or "Codice" not in first[0]) else first
                    if not header:
                        continue
                    hmap = {h.strip(): i for i, h in enumerate(header)}

                    def col_idx(name: str, fallback: int) -> int:
                        if name in hmap:
                            return hmap[name]
                        # Partial match fallback
                        nl = name.lower()
                        for k, v in hmap.items():
                            if nl in k.lower():
                                return v
                        return fallback

                    i_code = col_idx("Codice comune", 0)
                    i_births = col_idx("Nati vivi - Totale", 31)
                    i_deaths = col_idx("Morti - Totale", 32)
                    i_nat = col_idx("Saldo naturale - Totale", 33)
                    i_int = col_idx("Saldo migratorio interno - Totale", 36)
                    i_ext = col_idx("Saldo migratorio con l'estero - Totale", 39)
                    i_end = col_idx("Popolazione censita al 31 dicembre - Totale", 41)
                    min_cols = max(i_code, i_births, i_deaths, i_nat, i_int, i_ext, i_end) + 1

                    for row in rows:
                        if len(row) < min_cols:
                            continue
                        code = row[i_code].strip().zfill(6)
                        if code not in known_codes:
                            continue
                        try:
                            demo[code] = {
                                "births": _parse_int(row[i_births]),
                                "deaths": _parse_int(row[i_deaths]),
                                "nat_bal": _parse_int(row[i_nat]),
                                "mig_int": _parse_int(row[i_int]),
                                "mig_ext": _parse_int(row[i_ext]),
                                "end_pop": _parse_int(row[i_end]),
                            }
                        except ValueError:
                            continue
        except Exception as e:
            print(f"[it_istat] P2 skip {zp}: {e}")

    print(f"[it_istat] P02: {len(demo)} comuni ({len(zips)} zip)")
    return demo


def _norm_prov_name(nm: str) -> str:
    nm = nm.strip().upper().replace("'", "").replace("\u2019", "").replace("-", " ").replace("_", " ")
    for a, b in (("À", "A"), ("È", "E"), ("É", "E"), ("Ì", "I"), ("Ò", "O"), ("Ù", "U")):
        nm = nm.replace(a, b)
    return " ".join(nm.split())


def load_tvm_life_expectancy(paths: dict[str, str], provs: list[dict]) -> dict[str, float]:
    """Read provincial life expectancy at birth from TVM 2024. Returns {prov_code_str: life_expect}."""
    tvm_zip = _find_istat_dir(paths, "istat_demo/tvm/datiprovincialicompleti2024.zip")
    if not tvm_zip:
        return {}
    life_by_name: dict[str, float] = {}
    life_by_code: dict[str, float] = {}
    try:
        with zipfile.ZipFile(tvm_zip) as z:
            csv_name = next((n for n in z.namelist() if n.lower().endswith(".csv")), z.namelist()[0])
            with z.open(csv_name) as fh:
                rows = list(csv.reader(io.TextIOWrapper(fh, encoding="utf-8-sig")))
        if not rows:
            return {}
        hmap = {h.strip(): i for i, h in enumerate(rows[0])}
        i_code = hmap.get("Cod. provincia", 0)
        i_prov = hmap.get("Provincia", 1)
        i_sex = hmap.get("Sesso", 2)
        i_age = hmap.get("Età", 3)
        i_e0 = hmap.get("Speranza di vita", 9)
        for r in rows[1:]:
            if len(r) <= max(i_code, i_prov, i_sex, i_age, i_e0):
                continue
            if r[i_sex].strip() != "Maschi e femmine" or r[i_age].strip() != "0":
                continue
            try:
                val = float(r[i_e0].strip().replace(",", "."))
            except ValueError:
                continue
            life_by_name[_norm_prov_name(r[i_prov])] = val
            life_by_code[r[i_code].strip()] = val
    except Exception as e:
        print(f"[it_istat] TVM parse error: {e}")
        return {}

    out: dict[str, float] = {}
    for p in provs:
        pcode = str(p["code"])
        key = _norm_prov_name(p["name"])
        le = life_by_name.get(key)
        if le is None and key == "AOSTA":
            le = life_by_name.get("VALLE DAOSTA/VALLEE DAOSTE")
        if le is None:
            for k, v in life_by_name.items():
                if k.startswith(key) or key.startswith(k):
                    le = v
                    break
        if le is None:
            # fallback by raw province code if matching (e.g. 1..111)
            le = life_by_code.get(pcode)
        if le is not None:
            out[pcode] = round(le, 2)
    print(f"[it_istat] TVM life expectancy matched {len(out)}/{len(provs)} provinces")
    return out

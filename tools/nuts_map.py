#!/usr/bin/env python3
"""Italian province plates (sigla) -> NUTS 3 codes, checked name by name against the Eurostat geo codelist.

Earlier versions had 14 Sicilian and Venetian provinces swapped (Venezia carried Verona's GDP, Palermo Trapani's...).
"""
from __future__ import annotations

SIGLA_TO_NUTS3 = {
    "TO": "ITC11", "VC": "ITC12", "BI": "ITC13", "VB": "ITC14", "NO": "ITC15", "CN": "ITC16", "AT": "ITC17", "AL": "ITC18",
    "AO": "ITC20",
    "IM": "ITC31", "SV": "ITC32", "GE": "ITC33", "SP": "ITC34",
    "VA": "ITC41", "CO": "ITC42", "LC": "ITC43", "SO": "ITC44", "MI": "ITC4C", "BG": "ITC46", "BS": "ITC47",
    "PV": "ITC48", "CR": "ITC4A", "MB": "ITC4D", "LO": "ITC49", "MN": "ITC4B",
    "BZ": "ITH10", "TN": "ITH20",
    "VR": "ITH31", "VI": "ITH32", "BL": "ITH33", "TV": "ITH34", "VE": "ITH35", "PD": "ITH36", "RO": "ITH37",
    "PN": "ITH41", "UD": "ITH42", "GO": "ITH43", "TS": "ITH44",
    "PC": "ITH51", "PR": "ITH52", "RE": "ITH53", "MO": "ITH54", "BO": "ITH55", "FE": "ITH56", "RA": "ITH57",
    "FC": "ITH58", "RN": "ITH59",
    "MS": "ITI11", "LU": "ITI12", "PT": "ITI13", "FI": "ITI14", "PO": "ITI15", "LI": "ITI16", "PI": "ITI17",
    "AR": "ITI18", "SI": "ITI19", "GR": "ITI1A",
    "PG": "ITI21", "TR": "ITI22",
    "PU": "ITI31", "AN": "ITI32", "MC": "ITI33", "AP": "ITI34", "FM": "ITI35",
    "VT": "ITI41", "RI": "ITI42", "RM": "ITI43", "LT": "ITI44", "FR": "ITI45",
    "AQ": "ITF11", "TE": "ITF12", "PE": "ITF13", "CH": "ITF14",
    "IS": "ITF21", "CB": "ITF22",
    "CE": "ITF31", "BN": "ITF32", "NA": "ITF33", "AV": "ITF34", "SA": "ITF35",
    "FG": "ITF46", "BA": "ITF47", "BT": "ITF48", "BR": "ITF44", "TA": "ITF43", "LE": "ITF45",
    "PZ": "ITF51", "MT": "ITF52",
    "CS": "ITF61", "KR": "ITF62", "CZ": "ITF63", "VV": "ITF64", "RC": "ITF65",
    "TP": "ITG11", "PA": "ITG12", "ME": "ITG13", "AG": "ITG14", "CL": "ITG15", "EN": "ITG16", "CT": "ITG17",
    "RG": "ITG18", "SR": "ITG19",
    "SS": "ITG2D", "NU": "ITG2E", "CA": "ITG2F", "OR": "ITG2G", "SU": "ITG2H",
}

NUTS2_OF_NUTS3 = {n3: (n3[:4] if len(n3) >= 4 else n3) for n3 in SIGLA_TO_NUTS3.values()}

REGION_OF_NUTS2 = {
    "ITC1": "Piemonte", "ITC2": "Valle d'Aosta", "ITC3": "Liguria", "ITC4": "Lombardia",
    "ITH1": "Trentino-Alto Adige", "ITH2": "Trentino-Alto Adige", "ITH3": "Veneto", "ITH4": "Friuli-Venezia Giulia",
    "ITH5": "Emilia-Romagna",
    "ITI1": "Toscana", "ITI2": "Umbria", "ITI3": "Marche", "ITI4": "Lazio",
    "ITF1": "Abruzzo", "ITF2": "Molise", "ITF3": "Campania", "ITF4": "Puglia", "ITF5": "Basilicata", "ITF6": "Calabria",
    "ITG1": "Sicilia", "ITG2": "Sardegna",
}


def nuts2_of(nuts3: str | None) -> str | None:
    if not nuts3:
        return None
    return nuts3[:4] if len(nuts3) >= 4 else nuts3


def region_of(nuts3: str | None) -> str:
    n2 = nuts2_of(nuts3)
    return REGION_OF_NUTS2.get(n2 or "", "")

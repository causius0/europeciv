#!/usr/bin/env python3
"""Capital of every province, at the town's own position (Wikidata P625 of the municipality), not a hex centre.

CAPITALS lists the official seats of the 96 French departements and 52 Spanish provinces / islands / cities; Italy's are the
comuni named like their province, with the exceptions in SEATS. Municipalities are matched by official code
(ISTAT P635, INSEE P374, INE P772); answers are cached in raw/capitals_cache2.json.
"""
import json, os, re, subprocess, unicodedata

from cfg import RAW, UA, jload, to_km

CACHE = os.path.join(RAW, "capitals_cache2.json")
OLD = jload(os.path.join(RAW, "capitals_cache.json")) if os.path.exists(os.path.join(RAW, "capitals_cache.json")) else {}
SEATS = {"Bolzano": "Bolzano/Bozen", "Forlì-Cesena": "Forlì", "Pesaro e Urbino": "Pesaro", "Massa-Carrara": "Massa",
         "Verbano-Cusio-Ossola": "Verbania", "Monza e della Brianza": "Monza", "Barletta-Andria-Trani": "Barletta",
         "Sud Sardegna": "Carbonia", "Reggio nell'Emilia": "Reggio nell'Emilia", "Reggio Calabria": "Reggio di Calabria"}
RENAME = {"Forli'-Cesena": "Forlì-Cesena", "Massa Carrara": "Massa-Carrara"}
SHOW = {"Bolzano/Bozen": "Bolzano", "Palmas de Gran Canaria, Las": "Las Palmas", "Mahón": "Maó"}
_FR = """FR101 Paris;FR102 Melun;FR103 Versailles;FR104 Évry-Courcouronnes;FR105 Nanterre;FR106 Bobigny;FR107 Créteil;FR108 Cergy;
FRB01 Bourges;FRB02 Chartres;FRB03 Châteauroux;FRB04 Tours;FRB05 Blois;FRB06 Orléans;FRC11 Dijon;FRC12 Nevers;FRC13 Mâcon;
FRC14 Auxerre;FRC21 Besançon;FRC22 Lons-le-Saunier;FRC23 Vesoul;FRC24 Belfort;FRD11 Caen;FRD12 Saint-Lô;FRD13 Alençon;
FRD21 Évreux;FRD22 Rouen;FRE11 Lille;FRE12 Arras;FRE21 Laon;FRE22 Beauvais;FRE23 Amiens;FRF11 Strasbourg;FRF12 Colmar;
FRF21 Charleville-Mézières;FRF22 Troyes;FRF23 Châlons-en-Champagne;FRF24 Chaumont;FRF31 Nancy;FRF32 Bar-le-Duc;FRF33 Metz;
FRF34 Épinal;FRG01 Nantes;FRG02 Angers;FRG03 Laval;FRG04 Le Mans;FRG05 La Roche-sur-Yon;FRH01 Saint-Brieuc;FRH02 Quimper;
FRH03 Rennes;FRH04 Vannes;FRI11 Périgueux;FRI12 Bordeaux;FRI13 Mont-de-Marsan;FRI14 Agen;FRI15 Pau;FRI21 Tulle;FRI22 Guéret;
FRI23 Limoges;FRI31 Angoulême;FRI32 La Rochelle;FRI33 Niort;FRI34 Poitiers;FRJ11 Carcassonne;FRJ12 Nîmes;FRJ13 Montpellier;
FRJ14 Mende;FRJ15 Perpignan;FRJ21 Foix;FRJ22 Rodez;FRJ23 Toulouse;FRJ24 Auch;FRJ25 Cahors;FRJ26 Tarbes;FRJ27 Albi;
FRJ28 Montauban;FRK11 Moulins;FRK12 Aurillac;FRK13 Le Puy-en-Velay;FRK14 Clermont-Ferrand;FRK21 Bourg-en-Bresse;FRK22 Privas;
FRK23 Valence;FRK24 Grenoble;FRK25 Saint-Étienne;FRK26 Lyon;FRK27 Chambéry;FRK28 Annecy;FRL01 Digne-les-Bains;FRL02 Gap;
FRL03 Nice;FRL04 Marseille;FRL05 Toulon;FRL06 Avignon;FRM01 Ajaccio;FRM02 Bastia"""
# INE codes: names in the LAU file are bilingual and inverted ("Coruña, A")
_ES = """ES111 15030 A Coruña;ES112 27028 Lugo;ES113 32054 Ourense;ES114 36038 Pontevedra;ES120 33044 Oviedo;ES130 39075 Santander;
ES211 01059 Vitoria-Gasteiz;ES212 20069 San Sebastián;ES213 48020 Bilbao;ES220 31201 Pamplona;ES230 26089 Logroño;
ES241 22125 Huesca;ES242 44216 Teruel;ES243 50297 Zaragoza;ES300 28079 Madrid;ES411 05019 Ávila;ES412 09059 Burgos;
ES413 24089 León;ES414 34120 Palencia;ES415 37274 Salamanca;ES416 40194 Segovia;ES417 42173 Soria;ES418 47186 Valladolid;
ES419 49275 Zamora;ES421 02003 Albacete;ES422 13034 Ciudad Real;ES423 16078 Cuenca;ES424 19130 Guadalajara;ES425 45168 Toledo;
ES431 06015 Badajoz;ES432 10037 Cáceres;ES511 08019 Barcelona;ES512 17079 Girona;ES513 25120 Lleida;ES514 43148 Tarragona;
ES521 03014 Alicante;ES522 12040 Castelló de la Plana;ES523 46250 Valencia;ES531 07026 Ibiza;ES532 07040 Palma;ES533 07032 Maó;
ES611 04013 Almería;ES612 11012 Cádiz;ES613 14021 Córdoba;ES614 18087 Granada;ES615 21041 Huelva;ES616 23050 Jaén;
ES617 29067 Málaga;ES618 41091 Sevilla;ES620 30030 Murcia;ES630 51001 Ceuta;ES640 52001 Melilla"""
CAPITALS = {}
for part in _FR.replace("\n", "").split(";"):
    k, n = part.split(" ", 1)
    CAPITALS[k] = (None, n)
for part in _ES.replace("\n", "").split(";"):
    k, c, n = part.split(" ", 2)
    CAPITALS[k] = (c, n)

# seats of regional government (NUTS 3 / province name)
REGIONAL = {"Torino", "Aosta", "Milano", "Trento", "Venezia", "Trieste", "Genova", "Bologna", "Firenze", "Perugia", "Ancona",
            "Roma", "L'Aquila", "Campobasso", "Napoli", "Bari", "Potenza", "Catanzaro", "Palermo", "Cagliari"}
REGIONAL_N3 = {"FR101", "FRB06", "FRC11", "FRD22", "FRE11", "FRF11", "FRG01", "FRH03", "FRI12", "FRJ23", "FRK26", "FRL04", "FRM01",
               "ES111", "ES120", "ES130", "ES211", "ES220", "ES230", "ES243", "ES300", "ES418", "ES425", "ES431", "ES511",
               "ES523", "ES532", "ES618", "ES620", "ES630", "ES640"}


def key(s):
    s = unicodedata.normalize("NFD", s.lower())
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in s if not unicodedata.combining(c))).strip()


def coordinates(provs, muni):
    """{province code: (qid, lon, lat, municipality id, capital name)}; also fixes two Italian province names"""
    by = {}
    for i, m in enumerate(muni):
        by.setdefault(m["prov"], []).append(m)
    want = {}
    for i, p in enumerate(provs):
        if p["country"] == "IT":
            p["name"] = RENAME.get(p["name"], p["name"])
            seat = SEATS.get(p["name"], p["name"])
            m = next(m for m in by[i] if key(m["name"]) == key(seat))
            want[p["code"]] = (m["id"], SHOW.get(seat, p["name"] if p["name"] not in SEATS else seat.replace("Reggio di", "Reggio")), m)
        else:
            code, name = CAPITALS[p["code"]]
            m = next(m for m in by[i] if (m["id"] == code if code else key(m["name"]) == key(name)))
            want[p["code"]] = (m["id"], name, m)
    cache = jload(CACHE) if os.path.exists(CACHE) else {}
    for iso, prop in (("IT", "P635"), ("FR", "P374"), ("ES", "P772")):
        todo = [v[0] for k, v in want.items() if k[:2] == iso and iso + v[0] not in cache]
        if not todo:
            continue
        q = "SELECT ?code ?i ?coord WHERE { VALUES ?code { %s } ?i wdt:%s ?code ; wdt:P625 ?coord . }" % (
            " ".join(f'"{c}"' for c in todo), prop)
        r = subprocess.run(["curl", "-sS", "--fail", "-m", "90", "-A", UA, "-H", "Accept: application/sparql-results+json",
                            "--data-urlencode", "query=" + q, "https://query.wikidata.org/sparql"], capture_output=True, text=True, check=True)
        for b in json.loads(r.stdout)["results"]["bindings"]:
            lon, lat = map(float, b["coord"]["value"][6:-1].split())
            cache.setdefault(iso + b["code"]["value"], []).append([b["i"]["value"].rsplit("/", 1)[-1], round(lon, 4), round(lat, 4)])
        with open(CACHE, "w") as f:
            json.dump(cache, f)
    out = {}
    for k, (mid, name, m) in want.items():
        best = None
        for q, lon, lat in cache.get(k[:2] + mid, []):
            x, y = to_km(lon, lat)
            d = ((x - m["x"]) ** 2 + (y - m["y"]) ** 2) ** .5
            if d < 60 and (best is None or d < best[0]):
                best = (d, q, lon, lat)
        old = OLD.get(mid) or OLD.get("name:" + m["name"])        # a handful of codes are missing on Wikidata
        if best is None and old:
            best = (0, None, *old)
        assert best, (k, name, mid, cache.get(k[:2] + mid))
        out[k] = (best[1], best[2], best[3], mid, name)
    return out

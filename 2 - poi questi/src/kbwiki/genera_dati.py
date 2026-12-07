"""Generatore dei dati sintetici del caso di studio.

Il generatore produce una sola volta l'elenco completo degli eventi (ordini,
resi con la relativa data di registrazione, rettifiche degli importi) e
costruisce poi il database "allo stato di" una data qualsiasi: vi compaiono
soltanto gli eventi registrati entro quella data. In questo modo lo stato su cui
si compila la wiki e quello su cui si pongono le domande derivano dalla stessa
storia, e la differenza tra i due e' fatta esattamente dalle registrazioni
tardive.
"""
import math
import os
import random
import sqlite3
from datetime import timedelta

from . import config as C

SCHEMA_SQL = """
CREATE TABLE aree (
    id INTEGER PRIMARY KEY,
    nome TEXT NOT NULL UNIQUE
);
CREATE TABLE punti_vendita (
    id INTEGER PRIMARY KEY,
    nome TEXT NOT NULL UNIQUE,
    area_id INTEGER NOT NULL REFERENCES aree(id),
    citta TEXT NOT NULL
);
CREATE TABLE articoli (
    id INTEGER PRIMARY KEY,
    nome TEXT NOT NULL UNIQUE,
    categoria TEXT NOT NULL,
    prezzo_listino REAL NOT NULL
);
CREATE TABLE ordini (
    id INTEGER PRIMARY KEY,
    data_consegna TEXT NOT NULL,
    punto_vendita_id INTEGER NOT NULL REFERENCES punti_vendita(id),
    articolo_id INTEGER NOT NULL REFERENCES articoli(id),
    quantita INTEGER NOT NULL,
    importo REAL NOT NULL,
    registrato_il TEXT NOT NULL,
    aggiornato_il TEXT NOT NULL
);
CREATE TABLE resi (
    id INTEGER PRIMARY KEY,
    ordine_id INTEGER NOT NULL REFERENCES ordini(id),
    data_reso TEXT NOT NULL,
    motivo TEXT NOT NULL,
    importo_rimborsato REAL NOT NULL,
    registrato_il TEXT NOT NULL
);
CREATE TABLE registro_modifiche (
    id INTEGER PRIMARY KEY,
    tabella TEXT NOT NULL,
    riga_id INTEGER NOT NULL,
    colonna TEXT NOT NULL,
    registrato_il TEXT NOT NULL
);
CREATE TABLE caricamenti (
    id INTEGER PRIMARY KEY,
    eseguito_il TEXT NOT NULL
);
CREATE INDEX idx_ordini_consegna ON ordini(data_consegna);
CREATE INDEX idx_ordini_aggiornato ON ordini(aggiornato_il);
CREATE INDEX idx_resi_data ON resi(data_reso);
CREATE INDEX idx_resi_registrato ON resi(registrato_il);
CREATE INDEX idx_registro ON registro_modifiche(tabella, colonna, registrato_il);
"""

CITTA = {
    "Lombardia": ["Milano", "Brescia", "Bergamo"],
    "Piemonte": ["Torino", "Novara", "Cuneo"],
    "Veneto": ["Verona", "Padova", "Venezia"],
    "Emilia-Romagna": ["Bologna", "Modena", "Parma"],
    "Lazio": ["Roma", "Latina", "Viterbo"],
}


def _poisson(rng, lam):
    """Campionamento di Poisson con l'algoritmo di Knuth (lam piccolo)."""
    soglia = math.exp(-lam)
    k, p = 0, 1.0
    while True:
        p *= rng.random()
        if p <= soglia:
            return k
        k += 1


def _scelta_pesata(rng, elementi, pesi):
    return _scelta_da_u(rng.random(), elementi, pesi)


def _scelta_da_u(u, elementi, pesi):
    x = u * sum(pesi)
    acc = 0.0
    for e, w in zip(elementi, pesi):
        acc += w
        if x < acc:
            return e
    return elementi[-1]


def genera_eventi(seme=C.SEME, prob_rettifica=None, ritardo=None, orizzonte=None):
    """Genera l'intera storia. Restituisce un dizionario di liste di tuple.

    Ordini, resi e rettifiche usano tre generatori distinti, e per ogni ordine si
    estrae sempre lo stesso numero di valori: variare un parametro dei resi o
    delle rettifiche non modifica quindi gli ordini generati.
    """
    prob_rettifica = C.PROB_RETTIFICA if prob_rettifica is None else prob_rettifica
    ritardo = C.RITARDO_REGISTRAZIONE if ritardo is None else ritardo
    orizzonte = orizzonte or C.DATA_ORIZZONTE
    rng_o, rng_r, rng_m = random.Random(seme), random.Random(seme + 1), random.Random(seme + 2)

    aree = [(i + 1, nome) for i, nome in enumerate(C.AREE)]
    punti = []
    for aid, area in aree:
        for j in range(C.PUNTI_PER_AREA):
            punti.append((len(punti) + 1, "%s %d" % (area, j + 1), aid, CITTA[area][j]))
    articoli = []
    for cat in C.CATEGORIE:
        for j in range(C.ARTICOLI_PER_CATEGORIA):
            prezzo = round(C.PREZZO_BASE[cat] * (0.5 + 1.3 * rng_o.random())) - 0.10
            articoli.append((len(articoli) + 1, "%s %02d" % (cat, j + 1), cat, round(prezzo, 2)))
    art_per_cat = {cat: [a for a in articoli if a[2] == cat] for cat in C.CATEGORIE}
    pesi_cat = [C.PESO_CATEGORIA[c] for c in C.CATEGORIE]
    area_di_punto = {p[0]: C.AREE[p[2] - 1] for p in punti}

    ordini, resi, rettifiche = [], [], []
    giorno = C.DATA_INIZIO
    while giorno <= orizzonte:
        anni = (giorno - C.DATA_INIZIO).days / 365.0
        fattore = (C.STAGIONALITA[giorno.month - 1] * C.PESO_GIORNO_SETTIMANA[giorno.weekday()]
                   * (1 + C.CRESCITA_ANNUA) ** anni)
        for pid, _nome, aid, _citta in punti:
            area = C.AREE[aid - 1]
            lam = (C.ORDINI_BASE_GIORNO * fattore * C.PESO_AREA[area]
                   * C.PESO_PUNTO[(pid - 1) % C.PUNTI_PER_AREA])
            for _ in range(_poisson(rng_o, lam)):
                cat = _scelta_pesata(rng_o, C.CATEGORIE, pesi_cat)
                art = art_per_cat[cat][rng_o.randrange(C.ARTICOLI_PER_CATEGORIA)]
                qta = _scelta_pesata(rng_o, [1, 2, 3, 4], [0.55, 0.25, 0.12, 0.08])
                sconto = _scelta_pesata(rng_o, [0.0, 0.05, 0.10], [0.70, 0.20, 0.10])
                importo = round(qta * art[3] * (1 - sconto), 2)
                oid = len(ordini) + 1
                ordini.append((oid, giorno, pid, art[0], qta, importo))

                # --- reso (cinque estrazioni fisse per ordine)
                u, d1, m1, v, w = (rng_r.random(), rng_r.random(), rng_r.random(),
                                   rng_r.random(), rng_r.random())
                p_reso = (C.TASSO_RESO_BASE * C.FATTORE_RESO_CATEGORIA[cat]
                          * C.FATTORE_RESO_AREA[area_di_punto[pid]])
                an = C.ANOMALIA
                if (area_di_punto[pid] == an["area"] and cat == an["categoria"]
                        and giorno.strftime("%Y-%m") == an["mese"]):
                    p_reso *= an["fattore"]
                if u < p_reso:
                    g0, g1 = C.GIORNI_RESO
                    data_reso = giorno + timedelta(days=g0 + int(d1 * (g1 - g0 + 1)))
                    motivo = _scelta_da_u(m1, C.MOTIVI_RESO, C.PESO_MOTIVO)
                    for soglia, a, b in ritardo:
                        if v < soglia:
                            giorni = a + int(w * (b - a + 1))
                            break
                    registrato = data_reso + timedelta(days=giorni)
                    resi.append((len(resi) + 1, oid, data_reso, motivo, importo, registrato))

                # --- rettifica dell'importo (tre estrazioni fisse per ordine)
                u2, d2, f2 = rng_m.random(), rng_m.random(), rng_m.random()
                if u2 < prob_rettifica:
                    g0, g1 = C.GIORNI_RETTIFICA
                    quando = giorno + timedelta(days=g0 + int(d2 * (g1 - g0 + 1)))
                    r0, r1 = C.RIDUZIONE_RETTIFICA
                    nuovo = round(importo * (r0 + f2 * (r1 - r0)), 2)
                    rettifiche.append((oid, nuovo, quando))
        giorno += timedelta(days=1)
    return {"aree": aree, "punti": punti, "articoli": articoli,
            "ordini": ordini, "resi": resi, "rettifiche": rettifiche}


def costruisci_db(percorso, eventi, alla_data):
    """Scrive il database SQLite che contiene gli eventi registrati entro `alla_data`."""
    os.makedirs(os.path.dirname(os.path.abspath(percorso)), exist_ok=True)
    if os.path.exists(percorso):
        os.remove(percorso)
    conn = sqlite3.connect(percorso)
    conn.executescript(SCHEMA_SQL)
    conn.executemany("INSERT INTO aree VALUES (?,?)", eventi["aree"])
    conn.executemany("INSERT INTO punti_vendita VALUES (?,?,?,?)", eventi["punti"])
    conn.executemany("INSERT INTO articoli VALUES (?,?,?,?)", eventi["articoli"])
    rett = {oid: (nuovo, quando) for oid, nuovo, quando in eventi["rettifiche"] if quando <= alla_data}
    righe_o, righe_m = [], []
    for oid, giorno, pid, aid, qta, importo in eventi["ordini"]:
        if giorno > alla_data:
            break  # gli ordini sono in ordine di data
        g = giorno.isoformat()
        if oid in rett:
            nuovo, quando = rett[oid]
            righe_o.append((oid, g, pid, aid, qta, nuovo, g, quando.isoformat()))
            righe_m.append(("ordini", oid, "importo", quando.isoformat()))
        else:
            righe_o.append((oid, g, pid, aid, qta, importo, g, g))
    conn.executemany("INSERT INTO ordini VALUES (?,?,?,?,?,?,?,?)", righe_o)
    conn.executemany(
        "INSERT INTO registro_modifiche (tabella, riga_id, colonna, registrato_il) VALUES (?,?,?,?)",
        sorted(righe_m, key=lambda r: (r[3], r[1])))
    conn.executemany(
        "INSERT INTO resi VALUES (?,?,?,?,?,?)",
        [(rid, oid, dr.isoformat(), motivo, rimb, reg.isoformat())
         for rid, oid, dr, motivo, rimb, reg in eventi["resi"] if reg <= alla_data])
    giorni = (alla_data - C.DATA_INIZIO).days + 1
    conn.executemany("INSERT INTO caricamenti VALUES (?,?)",
                     [(i + 1, (C.DATA_INIZIO + timedelta(days=i)).isoformat()) for i in range(giorni)])
    conn.commit()
    conn.execute("VACUUM")
    conn.close()
    return percorso


def riepilogo(percorso):
    conn = sqlite3.connect(percorso)
    out = {t: conn.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0]
           for t in ("aree", "punti_vendita", "articoli", "ordini", "resi", "registro_modifiche")}
    out["colonne"] = sum(len(conn.execute("PRAGMA table_info(%s)" % t).fetchall())
                         for t in ("aree", "punti_vendita", "articoli", "ordini", "resi",
                                   "registro_modifiche", "caricamenti"))
    conn.close()
    return out

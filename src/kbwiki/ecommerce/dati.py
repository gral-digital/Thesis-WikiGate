"""Dati del caso di studio: il reparto e-commerce di un brand di abbigliamento che vende online.

Il brand, Velaluna, e' inventato: vende in Europa dal proprio negozio Shopify e spedisce da un solo
magazzino. Il database e' quello che il reparto usa per i report. Lo alimenta ogni notte un caricamento
che legge due fonti:

- Shopify: mercati e paesi, prodotti e varianti, clienti, ordini e righe d'ordine, spedizioni
  (fulfillment), rimborsi e righe di rimborso, codici sconto. Le tabelle `shopify_*` usano i nomi dei
  campi di Shopify; le date sono riportate senza l'ora, nel fuso del negozio;
- il gestionale di magazzino: fornitori, ordini ai fornitori e giacenze di fine mese (`wms_*`).

A ogni riga il caricamento aggiunge `registrato_il` (quando la riga e' entrata nel database) e
`aggiornato_il`; ogni modifica successiva e' annotata in `registro_modifiche`.

I dati sono sintetici, ma non sono estratti tabella per tabella: derivano da una sola storia, simulata
giorno per giorno. Un ordine impegna la merce in magazzino; se la merce manca l'ordine attende
l'arrivo dal fornitore e parte dopo; la merce resa torna in magazzino; ogni lunedi' si riordina cio'
che e' sceso sotto la scorta minima, con le regole scritte nella pagina «politica-di-riordino». Ne
segue che vendite, spedizioni, resi, acquisti e giacenze tornano tra loro.

Nessun parametro e' stato scelto guardando l'esito della valutazione. Le affermazioni delle pagine che
i dati possono confermare o smentire sono verificate nei test (`TestCoerenzaTraTestoEDati`).

Come nel caso di base, il database "allo stato di" una data contiene soltanto cio' che a quella data
era stato registrato.
"""
import calendar
import collections
import math
import os
import random
import re
import sqlite3
from datetime import date, timedelta

from .. import config as C
from ..genera_dati import _poisson, _scelta_da_u

BRAND = "Velaluna"

SCHEMA_SQL = """
CREATE TABLE shopify_markets (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    handle TEXT NOT NULL UNIQUE,
    primary_market INTEGER NOT NULL
);
CREATE TABLE shopify_market_regions (
    id INTEGER PRIMARY KEY,
    market_id INTEGER NOT NULL REFERENCES shopify_markets(id),
    country_code TEXT NOT NULL UNIQUE,
    country_name TEXT NOT NULL UNIQUE
);
CREATE TABLE shopify_products (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL UNIQUE,
    product_type TEXT NOT NULL,
    vendor TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE shopify_variants (
    id INTEGER PRIMARY KEY,
    product_id INTEGER NOT NULL REFERENCES shopify_products(id),
    sku TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    price REAL NOT NULL
);
CREATE TABLE shopify_discount_codes (
    id INTEGER PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    value_type TEXT NOT NULL,
    value REAL NOT NULL,
    starts_at TEXT NOT NULL,
    ends_at TEXT
);
CREATE TABLE shopify_customers (
    id INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL,
    country_code TEXT NOT NULL REFERENCES shopify_market_regions(country_code),
    accepts_marketing INTEGER NOT NULL,
    registrato_il TEXT NOT NULL
);
CREATE TABLE shopify_orders (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    customer_id INTEGER NOT NULL REFERENCES shopify_customers(id),
    customer_order_index INTEGER NOT NULL,
    shipping_country_code TEXT NOT NULL REFERENCES shopify_market_regions(country_code),
    financial_status TEXT NOT NULL,
    fulfillment_status TEXT,
    cancelled_at TEXT,
    cancel_reason TEXT,
    payment_gateway TEXT NOT NULL,
    discount_code TEXT REFERENCES shopify_discount_codes(code),
    total_line_items_price REAL NOT NULL,
    total_discounts REAL NOT NULL,
    subtotal_price REAL NOT NULL,
    total_shipping REAL NOT NULL,
    total_tax REAL NOT NULL,
    total_price REAL NOT NULL,
    current_subtotal_price REAL NOT NULL,
    registrato_il TEXT NOT NULL,
    aggiornato_il TEXT NOT NULL
);
CREATE TABLE shopify_order_lines (
    id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES shopify_orders(id),
    product_id INTEGER NOT NULL REFERENCES shopify_products(id),
    variant_id INTEGER NOT NULL REFERENCES shopify_variants(id),
    sku TEXT NOT NULL,
    quantity INTEGER NOT NULL,
    price REAL NOT NULL,
    total_discount REAL NOT NULL,
    created_at TEXT NOT NULL,
    registrato_il TEXT NOT NULL
);
CREATE TABLE shopify_fulfillments (
    id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES shopify_orders(id),
    created_at TEXT NOT NULL,
    tracking_company TEXT NOT NULL,
    estimated_delivery_at TEXT NOT NULL,
    delivered_at TEXT,
    shipment_status TEXT NOT NULL,
    registrato_il TEXT NOT NULL,
    aggiornato_il TEXT NOT NULL
);
CREATE TABLE shopify_refunds (
    id INTEGER PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES shopify_orders(id),
    created_at TEXT NOT NULL,
    amount REAL NOT NULL,
    registrato_il TEXT NOT NULL
);
CREATE TABLE shopify_refund_lines (
    id INTEGER PRIMARY KEY,
    refund_id INTEGER NOT NULL REFERENCES shopify_refunds(id),
    order_line_id INTEGER NOT NULL REFERENCES shopify_order_lines(id),
    quantity INTEGER NOT NULL,
    subtotal REAL NOT NULL,
    reason TEXT NOT NULL,
    restock_type TEXT NOT NULL,
    created_at TEXT NOT NULL,
    registrato_il TEXT NOT NULL
);
CREATE TABLE wms_fornitori (
    id INTEGER PRIMARY KEY,
    nome TEXT NOT NULL UNIQUE,
    categoria TEXT NOT NULL,
    paese TEXT NOT NULL,
    giorni_consegna INTEGER NOT NULL
);
CREATE TABLE wms_ordini_fornitore (
    id INTEGER PRIMARY KEY,
    fornitore_id INTEGER NOT NULL REFERENCES wms_fornitori(id),
    sku TEXT NOT NULL REFERENCES shopify_variants(sku),
    data_ordine TEXT NOT NULL,
    quantita INTEGER NOT NULL,
    importo REAL NOT NULL,
    data_arrivo_prevista TEXT NOT NULL,
    data_arrivo TEXT,
    registrato_il TEXT NOT NULL,
    aggiornato_il TEXT NOT NULL
);
CREATE TABLE wms_giacenze (
    id INTEGER PRIMARY KEY,
    data_rilevazione TEXT NOT NULL,
    sku TEXT NOT NULL REFERENCES shopify_variants(sku),
    quantita INTEGER NOT NULL,
    valore REAL NOT NULL,
    registrato_il TEXT NOT NULL,
    aggiornato_il TEXT NOT NULL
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
CREATE INDEX idx_orders_created ON shopify_orders(created_at);
CREATE INDEX idx_orders_customer ON shopify_orders(customer_id);
CREATE INDEX idx_lines_order ON shopify_order_lines(order_id);
CREATE INDEX idx_lines_created ON shopify_order_lines(created_at);
CREATE INDEX idx_fulfillments_created ON shopify_fulfillments(created_at);
CREATE INDEX idx_fulfillments_order ON shopify_fulfillments(order_id);
CREATE INDEX idx_refunds_created ON shopify_refunds(created_at);
CREATE INDEX idx_refunds_order ON shopify_refunds(order_id);
CREATE INDEX idx_refund_lines_refund ON shopify_refund_lines(refund_id);
CREATE INDEX idx_customers_created ON shopify_customers(created_at);
CREATE INDEX idx_po_data ON wms_ordini_fornitore(data_ordine);
CREATE INDEX idx_giacenze_data ON wms_giacenze(data_rilevazione);
CREATE INDEX idx_registro ON registro_modifiche(tabella, colonna, registrato_il);
"""

# -------------------------------------------------------------------- mercati
# (nome del mercato, sigla, quota degli ordini, [(codice, paese, quota nel mercato, aliquota IVA)])
MERCATI = [
    ("Italia", "it", 0.46, [("IT", "Italia", 1.00, 0.22)]),
    ("DACH", "dach", 0.20, [("DE", "Germania", 0.70, 0.19), ("AT", "Austria", 0.18, 0.20),
                            ("CH", "Svizzera", 0.12, 0.081)]),
    ("Francia e Benelux", "fr-benelux", 0.15, [("FR", "Francia", 0.62, 0.20), ("NL", "Paesi Bassi", 0.18, 0.21),
                                               ("BE", "Belgio", 0.16, 0.21), ("LU", "Lussemburgo", 0.04, 0.17)]),
    ("Iberia", "iberia", 0.10, [("ES", "Spagna", 0.78, 0.21), ("PT", "Portogallo", 0.22, 0.23)]),
    ("Nord Europa", "nord-europa", 0.09, [("SE", "Svezia", 0.45, 0.25), ("DK", "Danimarca", 0.35, 0.25),
                                          ("FI", "Finlandia", 0.20, 0.255)]),
]
NOMI_MERCATI = [m[0] for m in MERCATI]
MERCATO_DI_PAESE = {codice: m[0] for m in MERCATI for codice, _n, _q, _iva in m[3]}
NOME_PAESE = {codice: nome for m in MERCATI for codice, nome, _q, _iva in m[3]}
IVA = {codice: iva for m in MERCATI for codice, _n, _q, iva in m[3]}

# ------------------------------------------------------------------- catalogo
CATEGORIE = ["T-shirt", "Felpe", "Pantaloni", "Giacche", "Accessori"]
PREFISSO_SKU = {"T-shirt": "TS", "Felpe": "FE", "Pantaloni": "PA", "Giacche": "GI", "Accessori": "AC"}
PRODOTTI = {
    "T-shirt": [("T-shirt Levante", 29.90), ("T-shirt Ponente", 29.90), ("T-shirt Scoglio", 34.90),
                ("T-shirt Riva", 34.90), ("Polo Marina", 49.90), ("Polo Vela", 54.90), ("Canotta Onda", 24.90),
                ("T-shirt Faro", 39.90)],
    "Felpe": [("Felpa Maestrale", 79.90), ("Felpa Scirocco", 79.90), ("Felpa Libeccio", 89.90),
              ("Felpa Grecale", 89.90), ("Cardigan Bora", 99.90), ("Maglione Tramontana", 109.90),
              ("Felpa Brezza", 69.90), ("Maglione Zefiro", 119.90)],
    "Pantaloni": [("Chino Lido", 79.90), ("Chino Molo", 84.90), ("Jeans Porto", 99.90), ("Jeans Darsena", 109.90),
                  ("Bermuda Baia", 59.90), ("Bermuda Caletta", 54.90), ("Pantalone Duna", 89.90),
                  ("Jogger Risacca", 69.90)],
    "Giacche": [("Giacca Burrasca", 189.90), ("Giubbino Mistral", 149.90), ("Parka Fortunale", 229.90),
                ("Gilet Bonaccia", 119.90), ("Giacca Cerata Ancora", 169.90), ("Piumino Aurora", 249.90)],
    "Accessori": [("Cappellino Timone", 24.90), ("Berretto Boa", 29.90), ("Sciarpa Schiuma", 39.90),
                  ("Zaino Stiva", 89.90), ("Borsa Cambusa", 69.90), ("Cintura Cima", 44.90), ("Calze Nodo", 19.90),
                  ("Portafoglio Bussola", 49.90), ("Telo Mare Laguna", 39.90), ("Marsupio Gavitello", 34.90)],
}
TAGLIE = [("S", 0.20), ("M", 0.36), ("L", 0.30), ("XL", 0.14)]      # gli accessori hanno una taglia unica
PESO_CATEGORIA = {"T-shirt": 0.28, "Felpe": 0.22, "Pantaloni": 0.20, "Giacche": 0.08, "Accessori": 0.22}
STAGIONE_CATEGORIA = {                                               # da gennaio a dicembre
    "T-shirt": [0.5, 0.6, 0.9, 1.3, 1.6, 1.8, 1.7, 1.4, 0.9, 0.6, 0.5, 0.6],
    "Felpe": [1.4, 1.2, 1.0, 0.7, 0.5, 0.4, 0.4, 0.6, 1.1, 1.5, 1.6, 1.6],
    "Pantaloni": [0.9, 0.9, 1.1, 1.2, 1.1, 1.0, 0.9, 0.8, 1.1, 1.1, 1.0, 0.9],
    "Giacche": [1.3, 1.0, 0.8, 0.5, 0.3, 0.2, 0.2, 0.4, 1.0, 1.6, 1.9, 1.8],
    "Accessori": [0.8, 0.8, 0.9, 1.0, 1.1, 1.2, 1.2, 1.0, 0.9, 0.9, 1.1, 1.6],
}

# --------------------------------------------------------------------- ordini
ORDINI_BASE_GIORNO = 46.0                 # valore atteso all'inizio del periodo, prima dei fattori
STAGIONALITA = [0.95, 0.85, 0.95, 1.00, 1.05, 1.05, 1.00, 0.85, 1.00, 1.05, 1.05, 1.20]
PESO_GIORNO_SETTIMANA = [1.10, 1.05, 1.00, 1.00, 0.95, 0.90, 1.15]     # lunedi' ... domenica
CRESCITA_ANNUA = 0.18
PESO_RIGHE = [0.58, 0.27, 0.10, 0.05]     # da una a quattro righe per ordine
PROB_DUE_PEZZI = 0.08
PROB_ANNULLAMENTO = 0.02
MOTIVI_ANNULLAMENTO = [("customer", 0.60), ("fraud", 0.25), ("other", 0.15)]
PAGAMENTI = {"DACH": [("shopify_payments", 0.45), ("paypal", 0.30), ("klarna", 0.25)],
             "Nord Europa": [("shopify_payments", 0.50), ("paypal", 0.20), ("klarna", 0.30)]}
PAGAMENTI_ALTRI = [("shopify_payments", 0.66), ("paypal", 0.26), ("klarna", 0.08)]
# quota degli ordini fatti da chi ha gia' comprato: cresce con la base dei clienti
RIACQUISTO_INIZIALE, RIACQUISTO_A_REGIME, GIORNI_A_REGIME = 0.10, 0.34, 730
GIORNI_MINIMI_TRA_ACQUISTI = 21           # chi ha appena ordinato non riordina subito
# consenso al marketing: lo da' chi si iscrive alla newsletter per avere il codice di benvenuto, e una parte degli altri
PROB_MARKETING_SENZA_CODICE = 0.22

# spedizione al cliente: gratuita da una soglia di spesa, altrimenti un contributo (pagina «spese-di-spedizione»)
SOGLIA_SPEDIZIONE_GRATUITA = {"Italia": 59.0, "DACH": 99.0, "Francia e Benelux": 99.0, "Iberia": 99.0,
                              "Nord Europa": 119.0}
CONTRIBUTO_SPEDIZIONE = {"Italia": 4.90, "DACH": 7.90, "Francia e Benelux": 7.90, "Iberia": 7.90, "Nord Europa": 9.90}

# ------------------------------------------------------------ sconti e promozioni
SCONTO_BENVENUTO, PROB_BENVENUTO = ("WELCOME10", 10.0), 0.35          # sul primo ordine
SCONTO_AMICI, PROB_AMICI = ("AMICI10", 10.0), 0.05                    # sul primo ordine di chi e' stato invitato
BLACK_FRIDAY = {2024: date(2024, 11, 29), 2025: date(2025, 11, 28), 2026: date(2026, 11, 27)}


def promozioni():
    """Campagne promozionali: (codice, sconto in percento, primo giorno, ultimo giorno, quota di ordini che
    usa il codice, fattore sul numero di ordini). I saldi durano tutto gennaio e tutto luglio; la settimana del
    Black Friday va dal lunedi' precedente al lunedi' successivo."""
    campagne = []
    for anno in (2024, 2025, 2026):
        aa = anno % 100
        campagne.append(("INVERNO%02d" % aa, 20.0, date(anno, 1, 2), date(anno, 1, 31), 0.55, 1.25))
        campagne.append(("ESTATE%02d" % aa, 20.0, date(anno, 7, 1), date(anno, 7, 31), 0.55, 1.25))
        bf = BLACK_FRIDAY[anno]
        campagne.append(("BLACK%02d" % aa, 25.0, bf - timedelta(days=4), bf + timedelta(days=3), 0.85, 2.6))
    return campagne


# ----------------------------------------------------------------- spedizioni
CORRIERI_PER_MERCATO = {"Italia": [("PostaRapida", 0.85), ("EuroParcel", 0.15)],
                        "DACH": [("AlpenLogistik", 0.80), ("EuroParcel", 0.20)]}
CORRIERE_ALTRI = [("EuroParcel", 1.0)]
GIORNI_DI_CONSEGNA = {"Italia": 2, "DACH": 4, "Francia e Benelux": 4, "Iberia": 5, "Nord Europa": 6}
PROB_RITARDO = {"PostaRapida": 0.05, "AlpenLogistik": 0.07, "EuroParcel": 0.10}
STAGIONE_RITARDO = [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.2, 1.0, 1.0, 1.2, 1.6]
PESO_GIORNI_RITARDO = [0.40, 0.25, 0.15, 0.08, 0.06, 0.04, 0.02]          # da 1 a 7 giorni
# sciopero nel centro di smistamento di AlpenLogistik a Monaco, dall'8 al 19 giugno 2026: sono in ritardo le
# spedizioni partite nei giorni dello sciopero e in quelli appena precedenti
ANOMALIA_RITARDO = {"corriere": "AlpenLogistik", "dal": date(2026, 6, 5), "al": date(2026, 6, 19), "fattore": 5.0}
PESO_GIORNI_PREPARAZIONE = [0.30, 0.45, 0.18, 0.07]                       # da 0 a 3 giorni lavorativi
PROB_GIORNO_IN_PIU_NEI_PICCHI = 0.5                                       # Black Friday e dicembre
CONFERMA_DI_CONSEGNA = [(0.90, 0, 0), (0.97, 1, 3), (1.00, 5, 20)]        # giorni tra consegna e conferma
PROB_PACCO_SMARRITO = 0.003
GIORNI_RIMBORSO_SMARRITO = (15, 25)

# ----------------------------------------------------------------------- resi
PROB_RESO = {"T-shirt": 0.09, "Felpe": 0.12, "Pantaloni": 0.20, "Giacche": 0.16, "Accessori": 0.04}
FATTORE_RESO_MERCATO = {"Italia": 0.90, "DACH": 1.35, "Francia e Benelux": 1.00, "Iberia": 0.95, "Nord Europa": 1.10}
# dal 1 settembre 2026 il reso e' gratuito anche nel mercato DACH (verbale del 14 ottobre 2026)
RESO_GRATUITO_DACH_DAL = date(2026, 9, 1)
FATTORE_RESO_GRATUITO = 1.45
COSTO_DEL_RESO = 4.90
MOTIVI_RESO = {"abbigliamento": [("SIZE_TOO_SMALL", 0.30), ("SIZE_TOO_LARGE", 0.24), ("UNWANTED", 0.20),
                                 ("NOT_AS_DESCRIBED", 0.13), ("DEFECTIVE", 0.08), ("WRONG_ITEM", 0.05)],
               "accessori": [("UNWANTED", 0.45), ("NOT_AS_DESCRIBED", 0.25), ("DEFECTIVE", 0.20), ("WRONG_ITEM", 0.10)]}
MOTIVI_SENZA_COSTO = ("DEFECTIVE", "WRONG_ITEM")
# lotto con la cerniera difettosa: i Jeans Darsena ordinati a settembre 2026
ANOMALIA_PRODOTTO = {"prodotto": "Jeans Darsena", "mese": "2026-09", "fattore": 2.5, "quota_difettosi": 0.70}
GIORNI_RIMBORSO = [(0.70, 6, 15), (0.95, 16, 30), (1.00, 31, 45)]         # dalla consegna al rimborso
PROB_RIENTRO_A_MAGAZZINO = 0.92                                           # merce resa rimessa in vendita

# ---------------------------------------------------------- fornitori e riordini
FORNITORI = [
    (1, "Maglificio Aurora", "T-shirt", "Italia", 21), (2, "Tessitura Lusitana", "T-shirt", "Portogallo", 28),
    (3, "Felpificio Brenta", "Felpe", "Italia", 24), (4, "Malhas do Norte", "Felpe", "Portogallo", 30),
    (5, "Confezioni Sile", "Pantaloni", "Italia", 25), (6, "Denim Anatolia", "Pantaloni", "Turchia", 35),
    (7, "Sartoria Piave", "Giacche", "Italia", 30), (8, "Outerwear Baltica", "Giacche", "Polonia", 35),
    (9, "Pelletteria Arno", "Accessori", "Italia", 20), (10, "Accessori Levante", "Accessori", "Italia", 18),
]
PESO_FORNITORE = [0.6, 0.4]            # il primo fornitore di ogni categoria e' quello abituale
# regole della pagina «politica-di-riordino»
SETTIMANE_MEDIA = 8                    # settimane su cui si calcola la vendita media
SETTIMANE_SCORTA_MINIMA = 5
SETTIMANE_SCORTA_MINIMA_AUTUNNO = 7
MESI_AUTUNNO = (10, 11)                # in vista del Black Friday e di dicembre
SCORTA_MINIMA_PEZZI = 5
SETTIMANE_COPERTURA = 12               # disponibilita' a cui riporta un riordino
LOTTO_MINIMO, MULTIPLO_LOTTO = 20, 10
CORREZIONE_STAGIONALE = (0.7, 1.8)     # limiti dell'indice stagionale applicato alla vendita media
COSTO_SUL_PREZZO = (0.28, 0.40)        # quota del prezzo di vendita pagata al fornitore, fissa per fornitore e prodotto
COSTO_STANDARD = 0.34                  # costo a cui sono valutate le giacenze
PROB_ARRIVO_IN_RITARDO = 0.15
PROB_NOTA_CREDITO = 0.04
GIORNI_NOTA_CREDITO = (5, 20)          # dall'arrivo della merce
RIDUZIONE_NOTA_CREDITO = (0.88, 0.97)

# ------------------------------------------------------------------ giacenze
RITARDO_RILEVAZIONE = (1, 3)
PROB_RETTIFICA_INVENTARIO = 0.015
PROB_RETTIFICA_DOPO_LA_CONTA = 0.08
MESI_DELLA_CONTA = (6, 12)
GIORNI_RETTIFICA_INVENTARIO = (5, 35)

# Giorni dopo i quali un mese e' considerato consolidato. Per gli acquisti la finestra deve coprire il caso
# peggiore di un ordine emesso l'ultimo giorno del mese: consegna in 35 giorni, 15 di ritardo, nota di credito
# entro 20 giorni dall'arrivo. Un test controlla che nessuna modifica registrata superi la finestra dichiarata.
CONSOLIDAMENTO = {"ordini": 90, "spedizioni": 60, "giacenze": 45, "acquisti": 75}

# Stato del database su cui si compila la wiki, stato su cui si pongono le domande e giorno in cui vengono
# poste. Il caricamento della notte porta nel database cio' che e' stato registrato fino al giorno prima.
STATO_COMPILAZIONE = C.DATA_COMPILAZIONE
STATO_DOMANDE = date(2026, 11, 19)
OGGI = date(2026, 11, 20)


def _ritardo(u, w, soglie):
    for soglia, a, b in soglie:
        if u < soglia:
            return a + int(w * (b - a + 1))
    return None


def _fine_mese(giorno):
    return date(giorno.year, giorno.month, calendar.monthrange(giorno.year, giorno.month)[1])


def _lavorativo(giorno):
    """Primo giorno in cui il magazzino lavora (da lunedi' a sabato) a partire da `giorno`."""
    return giorno + timedelta(days=1) if giorno.weekday() == 6 else giorno


def _pesata(u, coppie):
    return _scelta_da_u(u, [c[0] for c in coppie], [c[1] for c in coppie])


def catalogo(seme=C.SEME):
    """Prodotti, varianti e fornitori: uguali in ogni stato del database."""
    rng = random.Random(seme + 30)
    prodotti, varianti, popolarita = [], [], {}
    for cat in CATEGORIE:
        for titolo, prezzo in PRODOTTI[cat]:
            pid = len(prodotti) + 1
            prodotti.append((pid, titolo, cat, BRAND, "active", "2023-11-06"))
            popolarita[pid] = 0.6 + rng.random()
            modello = titolo.split()[-1][:3].upper()
            for taglia, _peso in (TAGLIE if cat != "Accessori" else [("Unica", 1.0)]):
                sku = "%s-%s-%s" % (PREFISSO_SKU[cat], modello, "U" if taglia == "Unica" else taglia)
                varianti.append((len(varianti) + 1, pid, sku, taglia, prezzo))
    c0, c1 = COSTO_SUL_PREZZO
    costo = {(f[0], p[0]): c0 + (c1 - c0) * rng.random() for f in FORNITORI for p in prodotti if p[2] == f[2]}
    return {"prodotti": prodotti, "varianti": varianti, "popolarita": popolarita, "costo": costo}


def genera_eventi(seme=C.SEME, orizzonte=None):
    """Simula giorno per giorno la storia del negozio e del magazzino. Restituisce un dizionario di liste."""
    orizzonte = orizzonte or C.DATA_ORIZZONTE
    rng_o, rng_s, rng_r, rng_a, rng_g = [random.Random(seme + k) for k in (31, 32, 33, 34, 35)]
    cat = catalogo(seme)
    prodotti = {p[0]: p for p in cat["prodotti"]}
    varianti_di = collections.defaultdict(list)
    for v in cat["varianti"]:
        varianti_di[v[1]].append(v)
    prodotti_di = {c: [p for p in cat["prodotti"] if p[2] == c] for c in CATEGORIE}
    sku_di = {v[2]: v for v in cat["varianti"]}
    fornitori_di = {c: [f for f in FORNITORI if f[2] == c] for c in CATEGORIE}
    promo_del_giorno = {}
    for codice, valore, dal, al, uso, fattore in promozioni():
        g = dal
        while g <= al:
            promo_del_giorno[g] = (codice, valore, uso, fattore)
            g += timedelta(days=1)

    def picco(giorno):
        return giorno in promo_del_giorno and promo_del_giorno[giorno][0].startswith("BLACK") or (
            giorno.month == 12 and giorno.day <= 20)

    # ---- stato del magazzino
    def vendita_attesa_iniziale(v):
        """Pezzi a settimana attesi a inizio periodo, dai parametri: serve soltanto a fissare la scorta di partenza."""
        p = prodotti[v[1]]
        mese = C.DATA_INIZIO.month - 1
        quota_cat = PESO_CATEGORIA[p[2]] * STAGIONE_CATEGORIA[p[2]][mese] / sum(
            PESO_CATEGORIA[c] * STAGIONE_CATEGORIA[c][mese] for c in CATEGORIE)
        quota_prod = cat["popolarita"][p[0]] / sum(cat["popolarita"][x[0]] for x in prodotti_di[p[2]])
        quota_taglia = dict(TAGLIE).get(v[3], 1.0)
        righe = sum((i + 1) * w for i, w in enumerate(PESO_RIGHE)) * (1 + PROB_DUE_PEZZI)
        return 7 * ORDINI_BASE_GIORNO * STAGIONALITA[mese] * righe * quota_cat * quota_prod * quota_taglia

    finestra = 7 * SETTIMANE_MEDIA
    venduto = {sku: collections.deque([vendita_attesa_iniziale(v) / 7.0] * finestra, maxlen=finestra)
               for sku, v in sku_di.items()}
    disponibile = {sku: int(math.ceil(SETTIMANE_COPERTURA * vendita_attesa_iniziale(v) * (0.6 + 0.4 * rng_g.random())))
                   for sku, v in sku_di.items()}
    in_arrivo = {sku: [] for sku in sku_di}                  # [(arrivo, quantita)]
    arretrati = {sku: collections.deque() for sku in sku_di}  # [(indice dell'ordine, quantita)]

    clienti, clienti_di_paese, ordini_del_cliente, ultimo_ordine = [], collections.defaultdict(list), {}, {}
    ordini, righe, spedizioni, rimborsi, righe_rimborso, acquisti, giacenze = [], [], [], [], [], [], []
    arrivi_del_giorno = collections.defaultdict(list)        # data -> [(sku, quantita)]
    da_spedire = collections.defaultdict(list)               # data -> [indice dell'ordine]
    da_rimborsare = collections.defaultdict(list)            # data -> [(indice dell'ordine, smarrito)]

    def spedisci_quando_pronto(i, giorno):
        o = ordini[i]
        da_spedire[_lavorativo(giorno + timedelta(days=o["preparazione"]))].append(i)

    giorno = C.DATA_INIZIO
    while giorno <= orizzonte:
        mese = giorno.month - 1
        anni = (giorno - C.DATA_INIZIO).days / 365.0
        # 1. merce che arriva dai fornitori
        for sku, quantita in arrivi_del_giorno.pop(giorno, []):
            disponibile[sku] += quantita
            in_arrivo[sku] = [a for a in in_arrivo[sku] if a[0] > giorno]

        # 2. rimborsi del giorno: la merce resa in buono stato torna disponibile
        for i, smarrito in da_rimborsare.pop(giorno, []):
            o = ordini[i]
            rid = len(rimborsi) + 1
            articoli = 0.0
            rese = [r for r in o["righe"] if smarrito or r["reso"]]
            for r in rese:
                valore = round(r["prezzo"] * r["quantita"] - r["sconto"], 2)
                articoli += valore
                motivo = "LOST_IN_TRANSIT" if smarrito else r["motivo"]
                rientra = (not smarrito) and motivo != "DEFECTIVE" and r["u_rientro"] < PROB_RIENTRO_A_MAGAZZINO
                if rientra:
                    disponibile[r["sku"]] += r["quantita"]
                righe_rimborso.append((len(righe_rimborso) + 1, rid, r["id"], r["quantita"], valore, motivo,
                                       "return" if rientra else "no_restock", giorno))
            articoli = round(articoli, 2)
            if smarrito:
                importo = round(o["subtotale"] + o["spedizione"], 2)
            else:
                mercato = MERCATO_DI_PAESE[o["paese"]]
                gratuito = (mercato == "Italia" or any(r["motivo"] in MOTIVI_SENZA_COSTO for r in rese)
                            or (mercato == "DACH" and o["creato"] >= RESO_GRATUITO_DACH_DAL))
                importo = articoli if gratuito else round(max(0.0, articoli - COSTO_DEL_RESO), 2)
            rimborsi.append((rid, o["id"], giorno, importo))
            o["rimborso"] = {"data": giorno, "articoli": articoli, "importo": importo}

        # 3. gli ordini in attesa di merce vengono serviti nell'ordine in cui sono arrivati
        for sku, coda in arretrati.items():
            while coda and disponibile[sku] >= coda[0][1]:
                i, quantita = coda.popleft()
                disponibile[sku] -= quantita
                ordini[i]["mancanti"] -= 1
                if ordini[i]["mancanti"] == 0:
                    spedisci_quando_pronto(i, giorno)

        # 4. ordini del giorno
        promo = promo_del_giorno.get(giorno)
        fattore = (STAGIONALITA[mese] * PESO_GIORNO_SETTIMANA[giorno.weekday()] * (1 + CRESCITA_ANNUA) ** anni
                   * (promo[3] if promo else 1.0))
        pesi_cat = [PESO_CATEGORIA[c] * STAGIONE_CATEGORIA[c][mese] for c in CATEGORIE]
        quota_riacquisto = RIACQUISTO_INIZIALE + (RIACQUISTO_A_REGIME - RIACQUISTO_INIZIALE) * min(
            1.0, (giorno - C.DATA_INIZIO).days / float(GIORNI_A_REGIME))
        venduto_oggi = collections.Counter()
        for mercato, _sigla, quota, paesi in MERCATI:
            for _ in range(_poisson(rng_o, ORDINI_BASE_GIORNO * quota * fattore)):
                u = [rng_o.random() for _ in range(10)]      # dieci estrazioni fisse per ordine
                paese = _scelta_da_u(u[0], [p[0] for p in paesi], [p[2] for p in paesi])
                esistenti = clienti_di_paese[paese]
                cliente = None
                if esistenti and u[1] < quota_riacquisto:
                    candidato = esistenti[int(u[2] * len(esistenti))]
                    if (giorno - ultimo_ordine[candidato]).days >= GIORNI_MINIMI_TRA_ACQUISTI:
                        cliente = candidato
                if cliente is None:
                    cliente = len(clienti) + 1
                    clienti.append([cliente, giorno, paese, 1 if u[2] < PROB_MARKETING_SENZA_CODICE else 0])
                    esistenti.append(cliente)
                indice = ordini_del_cliente.get(cliente, 0) + 1
                ordini_del_cliente[cliente] = indice
                ultimo_ordine[cliente] = giorno
                oid = len(ordini) + 1
                le_righe, lordo, per_variante = [], 0.0, {}
                for _k in range(_scelta_da_u(u[3], [1, 2, 3, 4], PESO_RIGHE)):
                    w = [rng_o.random() for _ in range(4)]   # quattro estrazioni fisse per articolo scelto
                    categoria = _scelta_da_u(w[0], CATEGORIE, pesi_cat)
                    scelta = prodotti_di[categoria]
                    p = _scelta_da_u(w[1], scelta, [cat["popolarita"][x[0]] for x in scelta])
                    possibili = varianti_di[p[0]]
                    v = possibili[0] if len(possibili) == 1 else _scelta_da_u(w[2], possibili, [t[1] for t in TAGLIE])
                    quantita = 2 if w[3] < PROB_DUE_PEZZI else 1
                    lordo += v[4] * quantita
                    if v[0] in per_variante:                 # la stessa variante scelta due volte: una sola riga
                        per_variante[v[0]]["quantita"] += quantita
                        continue
                    per_variante[v[0]] = {"id": None, "prodotto": p[0], "variante": v[0], "sku": v[2],
                                          "quantita": quantita, "prezzo": v[4], "categoria": categoria,
                                          "titolo": p[1], "sconto": 0.0, "reso": False, "motivo": None,
                                          "u_rientro": 0.0}
                    le_righe.append(per_variante[v[0]])
                for k, r in enumerate(le_righe):
                    r["id"] = len(righe) + k + 1
                lordo = round(lordo, 2)
                codice, percento = None, 0.0
                if promo and u[4] < promo[2]:
                    codice, percento = promo[0], promo[1]
                elif indice == 1 and u[4] < PROB_BENVENUTO:
                    codice, percento = SCONTO_BENVENUTO
                    clienti[cliente - 1][3] = 1          # il codice di benvenuto si riceve iscrivendosi alla newsletter
                elif indice == 1 and u[5] < PROB_AMICI:
                    codice, percento = SCONTO_AMICI
                sconti = round(lordo * percento / 100.0, 2)
                assegnato = 0.0
                for k, r in enumerate(le_righe):             # lo sconto e' ripartito sulle righe in proporzione
                    if k == len(le_righe) - 1:
                        r["sconto"] = round(sconti - assegnato, 2)
                    else:
                        r["sconto"] = round(sconti * r["prezzo"] * r["quantita"] / lordo, 2)
                        assegnato += r["sconto"]
                subtotale = round(lordo - sconti, 2)
                spedizione = 0.0 if subtotale >= SOGLIA_SPEDIZIONE_GRATUITA[mercato] else CONTRIBUTO_SPEDIZIONE[mercato]
                totale = round(subtotale + spedizione, 2)
                iva = round(totale * IVA[paese] / (1 + IVA[paese]), 2)
                annullato = motivo_annullamento = None
                if u[6] < PROB_ANNULLAMENTO:
                    annullato = giorno + timedelta(days=int(u[7] * 3))
                    motivo_annullamento = _pesata(u[8], MOTIVI_ANNULLAMENTO)
                preparazione = _scelta_da_u(u[7], [0, 1, 2, 3], PESO_GIORNI_PREPARAZIONE)
                if picco(giorno) and u[8] < PROB_GIORNO_IN_PIU_NEI_PICCHI:
                    preparazione += 1
                o = {"id": oid, "creato": giorno, "cliente": cliente, "indice": indice, "paese": paese,
                     "pagamento": _pesata(u[9], PAGAMENTI.get(mercato, PAGAMENTI_ALTRI)), "codice": codice,
                     "lordo": lordo, "sconti": sconti, "subtotale": subtotale, "spedizione": spedizione, "iva": iva,
                     "totale": totale, "annullato": annullato, "motivo_annullamento": motivo_annullamento,
                     "preparazione": preparazione, "righe": le_righe, "mancanti": 0, "spedito": None,
                     "rimborso": None, "tempi": [rng_s.random() for _ in range(7)]}
                # resi: una estrazione fissa di quattro valori per riga, piu' due per l'ordine
                fattore_reso = FATTORE_RESO_MERCATO[mercato]
                if mercato == "DACH" and giorno >= RESO_GRATUITO_DACH_DAL:
                    fattore_reso *= FATTORE_RESO_GRATUITO
                for r in le_righe:
                    z = [rng_r.random() for _ in range(4)]
                    p_reso = PROB_RESO[r["categoria"]] * fattore_reso
                    motivi = MOTIVI_RESO["accessori" if r["categoria"] == "Accessori" else "abbigliamento"]
                    an = ANOMALIA_PRODOTTO
                    difettoso = r["titolo"] == an["prodotto"] and giorno.strftime("%Y-%m") == an["mese"]
                    if difettoso:
                        p_reso *= an["fattore"]
                    if z[0] < p_reso:
                        r["reso"] = True
                        r["motivo"] = "DEFECTIVE" if (difettoso and z[1] < an["quota_difettosi"]) else _pesata(z[2], motivi)
                    r["u_rientro"] = z[3]
                o["u_rimborso"] = [rng_r.random(), rng_r.random()]
                ordini.append(o)
                righe.extend(le_righe)
                if annullato is None:
                    for r in le_righe:
                        venduto_oggi[r["sku"]] += r["quantita"]
                        if not arretrati[r["sku"]] and disponibile[r["sku"]] >= r["quantita"]:
                            disponibile[r["sku"]] -= r["quantita"]
                        else:                                # merce esaurita: l'ordine attende l'arrivo
                            arretrati[r["sku"]].append((oid - 1, r["quantita"]))
                            o["mancanti"] += 1
                    if o["mancanti"] == 0:
                        spedisci_quando_pronto(oid - 1, giorno)
        for sku in sku_di:
            venduto[sku].append(venduto_oggi.get(sku, 0))

        # 5. spedizioni del giorno
        for i in da_spedire.pop(giorno, []):
            o = ordini[i]
            t = o["tempi"]
            mercato = MERCATO_DI_PAESE[o["paese"]]
            corriere = _pesata(t[0], CORRIERI_PER_MERCATO.get(mercato, CORRIERE_ALTRI))
            stimata = _lavorativo(giorno + timedelta(days=GIORNI_DI_CONSEGNA[mercato]))   # mai di domenica
            p = PROB_RITARDO[corriere] * STAGIONE_RITARDO[mese]
            an = ANOMALIA_RITARDO
            if corriere == an["corriere"] and an["dal"] <= giorno <= an["al"]:
                p *= an["fattore"]
            consegnata = confermata = None
            smarrito = t[5] < PROB_PACCO_SMARRITO
            if not smarrito:
                if t[1] < p:
                    consegnata = _lavorativo(stimata + timedelta(
                        days=_scelta_da_u(t[2], [1, 2, 3, 4, 5, 6, 7], PESO_GIORNI_RITARDO)))
                else:                                        # puntuale, a volte un giorno prima
                    consegnata = stimata - timedelta(days=min(int(t[2] * 2), GIORNI_DI_CONSEGNA[mercato] - 1))
                    if consegnata.weekday() == 6:
                        consegnata = stimata
                confermata = consegnata + timedelta(days=_ritardo(t[3], t[4], CONFERMA_DI_CONSEGNA))
            if smarrito:
                g0, g1 = GIORNI_RIMBORSO_SMARRITO
                da_rimborsare[_lavorativo(giorno + timedelta(days=g0 + int(t[6] * (g1 - g0 + 1))))].append((i, True))
            elif any(r["reso"] for r in o["righe"]):
                attesa = _ritardo(o["u_rimborso"][0], o["u_rimborso"][1], GIORNI_RIMBORSO)
                rimborso_il = _lavorativo(consegnata + timedelta(days=attesa))
                da_rimborsare[rimborso_il].append((i, False))
                confermata = min(confermata, rimborso_il)    # un reso arrivato in magazzino conferma la consegna
            o["spedito"] = giorno
            spedizioni.append((len(spedizioni) + 1, o["id"], giorno, corriere, stimata, consegnata, confermata, smarrito))

        # 6. ogni lunedi' si riordina cio' che e' sceso sotto la scorta minima
        if giorno.weekday() == 0:
            prossimo = giorno.month % 12
            for sku, v in sku_di.items():
                p = prodotti[v[1]]
                media = sum(venduto[sku]) / float(SETTIMANE_MEDIA)
                indice = STAGIONE_CATEGORIA[p[2]][prossimo] / STAGIONE_CATEGORIA[p[2]][mese]
                attesa = media * min(CORREZIONE_STAGIONALE[1], max(CORREZIONE_STAGIONALE[0], indice))
                settimane = SETTIMANE_SCORTA_MINIMA_AUTUNNO if giorno.month in MESI_AUTUNNO else SETTIMANE_SCORTA_MINIMA
                minima = max(SCORTA_MINIMA_PEZZI, int(math.ceil(settimane * attesa)))
                posizione = (disponibile[sku] - sum(q for _i, q in arretrati[sku])
                             + sum(q for _quando, q in in_arrivo[sku]))
                if posizione < minima:
                    y = [rng_a.random() for _ in range(7)]   # sette estrazioni fisse per ordine al fornitore
                    forn = _scelta_da_u(y[0], fornitori_di[p[2]], PESO_FORNITORE)
                    quantita = max(LOTTO_MINIMO, int(math.ceil(SETTIMANE_COPERTURA * attesa)) - posizione)
                    quantita = MULTIPLO_LOTTO * int(math.ceil(quantita / float(MULTIPLO_LOTTO)))
                    data_ordine = giorno + timedelta(days=int(y[1] * 3))
                    prevista = data_ordine + timedelta(days=forn[4])
                    if y[2] < PROB_ARRIVO_IN_RITARDO:
                        arrivo = _lavorativo(prevista + timedelta(days=5 + int(y[3] * 10)))
                    else:                                    # puntuale, fino a tre giorni prima
                        arrivo = prevista - timedelta(days=int(y[3] * 4))
                        if arrivo.weekday() == 6:            # la domenica il magazzino non riceve merce
                            arrivo -= timedelta(days=1)
                    importo = round(quantita * v[4] * cat["costo"][(forn[0], p[0])], 2)
                    nota = None
                    if y[4] < PROB_NOTA_CREDITO:
                        g0, g1 = GIORNI_NOTA_CREDITO
                        r0, r1 = RIDUZIONE_NOTA_CREDITO
                        nota = (round(importo * (r0 + y[5] * (r1 - r0)), 2),
                                arrivo + timedelta(days=g0 + int(y[6] * (g1 - g0 + 1))))
                    acquisti.append((forn[0], sku, data_ordine, quantita, importo, prevista, arrivo, nota))
                    in_arrivo[sku].append((arrivo, quantita))
                    arrivi_del_giorno[arrivo].append((sku, quantita))

        # 7. rilevazione di fine mese
        if giorno == _fine_mese(giorno):
            for sku, v in sku_di.items():
                u_r, u_n, d_n, u_d = [rng_g.random() for _ in range(4)]
                vera = disponibile[sku]
                r0, r1 = RITARDO_RILEVAZIONE
                registrata = giorno + timedelta(days=r0 + int(u_r * (r1 - r0 + 1)))
                p = PROB_RETTIFICA_DOPO_LA_CONTA if giorno.month in MESI_DELLA_CONTA else PROB_RETTIFICA_INVENTARIO
                scritta = max(0, vera + [-4, -3, -2, -1, 1, 2][int(u_d * 6)]) if u_n < p else vera
                valore = lambda q: round(q * v[4] * COSTO_STANDARD, 2)
                correzione = None
                if scritta != vera:
                    g0, g1 = GIORNI_RETTIFICA_INVENTARIO
                    correzione = (vera, valore(vera), giorno + timedelta(days=g0 + int(d_n * (g1 - g0 + 1))))
                giacenze.append((len(giacenze) + 1, giorno, sku, scritta, valore(scritta), registrata, correzione))
        giorno += timedelta(days=1)

    acquisti.sort(key=lambda a: (a[2], a[1]))
    acquisti = [(i + 1,) + a for i, a in enumerate(acquisti)]
    return {"catalogo": cat, "clienti": clienti, "ordini": ordini, "righe": righe, "spedizioni": spedizioni,
            "rimborsi": rimborsi, "righe_rimborso": righe_rimborso, "acquisti": acquisti, "giacenze": giacenze}


def costruisci_db(percorso, eventi, alla_data):
    """Scrive il database allo stato di `alla_data`: contiene cio' che a quella data era stato registrato."""
    os.makedirs(os.path.dirname(os.path.abspath(percorso)), exist_ok=True)
    if os.path.exists(percorso):
        os.remove(percorso)
    conn = sqlite3.connect(percorso)
    conn.executescript(SCHEMA_SQL)
    cat = eventi["catalogo"]
    regioni = []
    for i, (nome, sigla, _quota, paesi) in enumerate(MERCATI):
        conn.execute("INSERT INTO shopify_markets VALUES (?,?,?,?)", (i + 1, nome, sigla, 1 if i == 0 else 0))
        regioni += [(i + 1, codice, paese) for codice, paese, _q, _iva in paesi]
    conn.executemany("INSERT INTO shopify_market_regions VALUES (?,?,?,?)",
                     [(k + 1,) + r for k, r in enumerate(regioni)])
    conn.executemany("INSERT INTO shopify_products VALUES (?,?,?,?,?,?)", cat["prodotti"])
    conn.executemany("INSERT INTO shopify_variants VALUES (?,?,?,?,?)", cat["varianti"])
    codici = [(SCONTO_BENVENUTO[0], SCONTO_BENVENUTO[1], C.DATA_INIZIO, None),
              (SCONTO_AMICI[0], SCONTO_AMICI[1], C.DATA_INIZIO, None)]
    codici += [(codice, valore, dal, al) for codice, valore, dal, al, _uso, _f in promozioni()]
    codici = sorted((c for c in codici if c[2] <= alla_data), key=lambda c: (c[2], c[0]))   # creati alla partenza
    conn.executemany("INSERT INTO shopify_discount_codes VALUES (?,?,?,?,?,?)",
                     [(k + 1, c[0], "percentage", c[1], c[2].isoformat(), c[3].isoformat() if c[3] else None)
                      for k, c in enumerate(codici)])
    conn.executemany("INSERT INTO wms_fornitori VALUES (?,?,?,?,?)", FORNITORI)
    conn.executemany("INSERT INTO shopify_customers VALUES (?,?,?,?,?)",
                     [(cid, g.isoformat(), paese, m, g.isoformat())
                      for cid, g, paese, m in eventi["clienti"] if g <= alla_data])

    modifiche, righe_o, righe_l = [], [], []
    for o in eventi["ordini"]:
        if o["creato"] > alla_data:
            break                                            # gli ordini sono in ordine di data
        g, aggiornato = o["creato"].isoformat(), o["creato"]
        finanziario, evasione, annullato, motivo, attuale = "paid", None, None, None, o["subtotale"]
        if o["annullato"] is not None and o["annullato"] <= alla_data:
            finanziario, annullato, motivo, attuale = "voided", o["annullato"].isoformat(), o["motivo_annullamento"], 0.0
            aggiornato = max(aggiornato, o["annullato"])
            modifiche += [("shopify_orders", o["id"], c, annullato)
                          for c in ("cancelled_at", "financial_status", "current_subtotal_price")]
        if o["spedito"] is not None and o["spedito"] <= alla_data:
            evasione, aggiornato = "fulfilled", max(aggiornato, o["spedito"])
            modifiche.append(("shopify_orders", o["id"], "fulfillment_status", o["spedito"].isoformat()))
        rimborso = o["rimborso"]
        if rimborso is not None and rimborso["data"] <= alla_data:
            # come in Shopify: rimborsato se e' tornato al cliente l'intero importo pagato, altrimenti in parte
            finanziario = "refunded" if rimborso["importo"] >= o["totale"] - 0.005 else "partially_refunded"
            attuale = round(max(0.0, o["subtotale"] - rimborso["articoli"]), 2)
            aggiornato = max(aggiornato, rimborso["data"])
            modifiche += [("shopify_orders", o["id"], c, rimborso["data"].isoformat())
                          for c in ("financial_status", "current_subtotal_price")]
        righe_o.append((o["id"], "#%d" % (1000 + o["id"]), g, o["cliente"], o["indice"], o["paese"], finanziario,
                        evasione, annullato, motivo, o["pagamento"], o["codice"], o["lordo"], o["sconti"],
                        o["subtotale"], o["spedizione"], o["iva"], o["totale"], attuale, g, aggiornato.isoformat()))
        righe_l += [(r["id"], o["id"], r["prodotto"], r["variante"], r["sku"], r["quantita"], r["prezzo"],
                     r["sconto"], g, g) for r in o["righe"]]
    conn.executemany("INSERT INTO shopify_orders VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", righe_o)
    conn.executemany("INSERT INTO shopify_order_lines VALUES (?,?,?,?,?,?,?,?,?,?)", righe_l)

    smarriti = {s[1] for s in eventi["spedizioni"] if s[7]}
    rimborsati = {r[1]: r[2] for r in eventi["rimborsi"] if r[2] <= alla_data and r[1] in smarriti}
    righe_f = []
    for fid, oid, spedita, corriere, stimata, consegnata, confermata, _smarrito in eventi["spedizioni"]:
        if spedita > alla_data:
            break
        s, aggiornato, arrivata, stato = spedita.isoformat(), spedita, None, "in_transit"
        if confermata is not None and confermata <= alla_data:
            arrivata, stato, aggiornato = consegnata.isoformat(), "delivered", confermata
            modifiche += [("shopify_fulfillments", fid, c, confermata.isoformat())
                          for c in ("delivered_at", "shipment_status")]
        elif oid in rimborsati:                              # pacco smarrito: lo si sa quando viene rimborsato
            stato, aggiornato = "failure", rimborsati[oid]
            modifiche.append(("shopify_fulfillments", fid, "shipment_status", rimborsati[oid].isoformat()))
        righe_f.append((fid, oid, s, corriere, stimata.isoformat(), arrivata, stato, s, aggiornato.isoformat()))
    conn.executemany("INSERT INTO shopify_fulfillments VALUES (?,?,?,?,?,?,?,?,?)", righe_f)
    conn.executemany("INSERT INTO shopify_refunds VALUES (?,?,?,?,?)",
                     [(rid, oid, g.isoformat(), importo, g.isoformat())
                      for rid, oid, g, importo in eventi["rimborsi"] if g <= alla_data])
    conn.executemany("INSERT INTO shopify_refund_lines VALUES (?,?,?,?,?,?,?,?,?)",
                     [(lid, rid, riga, q, valore, motivo, tipo, g.isoformat(), g.isoformat())
                      for lid, rid, riga, q, valore, motivo, tipo, g in eventi["righe_rimborso"] if g <= alla_data])

    righe_a = []
    for aid, fid, sku, data_ordine, quantita, importo, prevista, arrivo, nota in eventi["acquisti"]:
        if data_ordine > alla_data:
            continue
        g, aggiornato, arrivata = data_ordine.isoformat(), data_ordine, None
        if arrivo <= alla_data:                              # l'arrivo della merce e' una modifica della riga
            arrivata, aggiornato = arrivo.isoformat(), max(aggiornato, arrivo)
            modifiche.append(("wms_ordini_fornitore", aid, "data_arrivo", arrivata))
        if nota is not None and nota[1] <= alla_data:        # la nota di credito riduce l'importo
            importo, aggiornato = nota[0], max(aggiornato, nota[1])
            modifiche.append(("wms_ordini_fornitore", aid, "importo", nota[1].isoformat()))
        righe_a.append((aid, fid, sku, g, quantita, importo, prevista.isoformat(), arrivata, g, aggiornato.isoformat()))
    conn.executemany("INSERT INTO wms_ordini_fornitore VALUES (?,?,?,?,?,?,?,?,?,?)", righe_a)

    righe_g = []
    for gid, fine, sku, quantita, valore, registrata, correzione in eventi["giacenze"]:
        if registrata > alla_data:
            continue
        r = registrata.isoformat()
        if correzione is not None and correzione[2] <= alla_data:
            quando = correzione[2].isoformat()
            righe_g.append((gid, fine.isoformat(), sku, correzione[0], correzione[1], r, quando))
            modifiche += [("wms_giacenze", gid, "quantita", quando), ("wms_giacenze", gid, "valore", quando)]
        else:
            righe_g.append((gid, fine.isoformat(), sku, quantita, valore, r, r))
    conn.executemany("INSERT INTO wms_giacenze VALUES (?,?,?,?,?,?,?)", righe_g)
    conn.executemany(
        "INSERT INTO registro_modifiche (tabella, riga_id, colonna, registrato_il) VALUES (?,?,?,?)",
        sorted(modifiche, key=lambda r: (r[3], r[0], r[1], r[2])))
    giorni = (alla_data - C.DATA_INIZIO).days + 1
    conn.executemany("INSERT INTO caricamenti VALUES (?,?)",
                     [(i + 1, (C.DATA_INIZIO + timedelta(days=i)).isoformat()) for i in range(giorni)])
    conn.commit()
    conn.execute("VACUUM")
    conn.close()
    return percorso


def tabelle(percorso):
    """Tabelle del database, in ordine di creazione."""
    conn = sqlite3.connect(percorso)
    nomi = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY rowid")]
    conn.close()
    return nomi


def riepilogo(percorso):
    conn = sqlite3.connect(percorso)
    nomi = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY rowid")]
    out = {"righe": {t: conn.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0] for t in nomi},
           "tabelle": len(nomi),
           "colonne": sum(len(conn.execute("PRAGMA table_info(%s)" % t).fetchall()) for t in nomi)}
    conn.close()
    return out


def schema_ddl():
    """Istruzioni CREATE TABLE di tutte le tabelle, senza gli indici."""
    return "\n".join(t.strip() for t in re.findall(r"CREATE TABLE.*?\);", SCHEMA_SQL, flags=re.S))

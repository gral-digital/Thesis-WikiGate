"""Valori veri ed esiti corretti del caso e-commerce, ricavati dai dati in modo indipendente.

I valori veri sono calcolati in Python sulle righe grezze del database. Il modulo non importa nulla dal
pacchetto della proposta: non usa le query generate dai contratti, ne' le query verificate, ne' le regole
di derivazione delle viste. Le definizioni delle misure sono riscritte qui a mano, dal glossario.
"""
import collections
import itertools
import sqlite3
from datetime import date

from valutazione import verita as base

ultimo_mese_chiuso, coincide = base.ultimo_mese_chiuso, base.coincide
MESI_IT = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
           "novembre", "dicembre"]


def periodo(livello, valore):
    """Primo e ultimo giorno del periodo; il livello `tutto` indica l'intero periodo dei dati."""
    return ("0000-01-01", "9999-12-31") if livello == "tutto" else base.periodo(livello, valore)


def mesi(livello, valore):
    """Mesi AAAA-MM che compongono il periodo; None per un giorno e per l'intero periodo dei dati."""
    return None if livello == "tutto" else base.mesi(livello, valore)

LUOGO_MASSIMO, PRODOTTO_MASSIMO = "tutti_i_mercati", "tutti_i_prodotti"

# tipo di ciascuna misura e, per i rapporti, numeratore e denominatore
MISURE = {
    "numero_ordini": ("flusso",), "fatturato": ("flusso",), "pezzi_venduti": ("flusso",),
    "fatturato_netto": ("flusso",),
    "valore_medio_ordine": ("rapporto", "fatturato", "numero_ordini"),
    "pezzi_per_ordine": ("rapporto", "pezzi_venduti", "numero_ordini"),
    "ordini_con_sconto": ("flusso",), "importo_sconti": ("flusso",),
    "quota_ordini_con_sconto": ("rapporto", "ordini_con_sconto", "numero_ordini"),
    "numero_rimborsi": ("flusso",), "importo_rimborsato": ("flusso",), "ordini_con_rimborso": ("flusso",),
    "tasso_di_reso": ("rapporto", "ordini_con_rimborso", "numero_ordini"),
    "rimborso_medio": ("rapporto", "importo_rimborsato", "numero_rimborsi"),
    "nuovi_clienti": ("flusso",), "ordini_di_riacquisto": ("flusso",),
    "quota_riacquisto": ("rapporto", "ordini_di_riacquisto", "numero_ordini"),
    "spedizioni": ("flusso",), "consegne_effettuate": ("flusso",), "consegne_in_ritardo": ("flusso",),
    "giorni_di_consegna": ("flusso",),
    "tasso_di_ritardo": ("rapporto", "consegne_in_ritardo", "consegne_effettuate"),
    "tempo_medio_di_consegna": ("rapporto", "giorni_di_consegna", "consegne_effettuate"),
    "pezzi_in_giacenza": ("stock",), "valore_giacenza": ("stock",),
    "pezzi_ordinati": ("flusso",), "importo_ordini_fornitore": ("flusso",), "numero_ordini_fornitore": ("flusso",),
    "costo_medio_per_pezzo": ("rapporto", "importo_ordini_fornitore", "pezzi_ordinati"),
}
# misure che non hanno un mercato, e misure che si possono chiedere per prodotto
SENZA_MERCATO = ("pezzi_in_giacenza", "valore_giacenza", "pezzi_ordinati", "importo_ordini_fornitore",
                 "numero_ordini_fornitore", "costo_medio_per_pezzo")
PER_PRODOTTO = ("fatturato", "pezzi_venduti") + SENZA_MERCATO


def _giorni(a, b):
    return (date.fromisoformat(b) - date.fromisoformat(a)).days


def _centesimi(x):
    return int(round(x * 100))


class Dati:
    """Righe grezze del database, caricate una volta."""

    def __init__(self, percorso_db):
        conn = sqlite3.connect("file:%s?mode=ro" % percorso_db, uri=True)
        mercati = dict(conn.execute("SELECT id, name FROM shopify_markets"))
        luogo = {codice: {"paese": nome, "mercato": mercati[mid]} for codice, nome, mid in conn.execute(
            "SELECT country_code, country_name, market_id FROM shopify_market_regions")}
        prodotti = {pid: (titolo, tipo) for pid, titolo, tipo in conn.execute(
            "SELECT id, title, product_type FROM shopify_products")}
        varianti, per_sku = {}, {}
        for vid, pid, sku, taglia in conn.execute("SELECT id, product_id, sku, title FROM shopify_variants"):
            v = {"variante": sku, "prodotto": prodotti[pid][0], "categoria": prodotti[pid][1], "taglia": taglia}
            varianti[vid], per_sku[sku] = v, v
        self.ordini = {}
        for (oid, giorno, paese, stato, annullato, motivo, pagamento, codice, sconti, spedizione, iva, totale,
             attuale, indice) in conn.execute(
                "SELECT id, created_at, shipping_country_code, financial_status, cancelled_at, cancel_reason, "
                "payment_gateway, discount_code, total_discounts, total_shipping, total_tax, total_price, "
                "current_subtotal_price, customer_order_index FROM shopify_orders"):
            self.ordini[oid] = dict(luogo[paese], giorno=giorno, valido=annullato is None, stato=stato,
                                    motivo_annullamento=motivo, pagamento=pagamento, codice=codice,
                                    sconti=_centesimi(sconti), spedizione=_centesimi(spedizione), iva=_centesimi(iva),
                                    totale=_centesimi(totale), attuale=_centesimi(attuale), indice=indice)
        self.righe, riga_per_id = [], {}
        for lid, oid, vid, quantita, prezzo, sconto in conn.execute(
                "SELECT id, order_id, variant_id, quantity, price, total_discount FROM shopify_order_lines"):
            o = self.ordini[oid]
            r = dict(varianti[vid], giorno=o["giorno"], paese=o["paese"], mercato=o["mercato"], valido=o["valido"],
                     quantita=quantita, centesimi=_centesimi(prezzo * quantita - sconto))
            self.righe.append(r)
            riga_per_id[lid] = r
        self.rimborsi, rimborso_per_id = [], {}
        for rid, oid, giorno, importo in conn.execute("SELECT id, order_id, created_at, amount FROM shopify_refunds"):
            o = self.ordini[oid]
            r = {"giorno": giorno, "paese": o["paese"], "mercato": o["mercato"], "centesimi": _centesimi(importo)}
            self.rimborsi.append(r)
            rimborso_per_id[rid] = r
        self.righe_rimborso = []
        for rid, lid, quantita, motivo, tipo in conn.execute(
                "SELECT refund_id, order_line_id, quantity, reason, restock_type FROM shopify_refund_lines"):
            riga, rimborso = riga_per_id[lid], rimborso_per_id[rid]
            self.righe_rimborso.append({
                "giorno": rimborso["giorno"], "paese": riga["paese"], "mercato": riga["mercato"],
                "variante": riga["variante"], "prodotto": riga["prodotto"], "categoria": riga["categoria"],
                "taglia": riga["taglia"], "quantita": quantita, "motivo": motivo, "rientrato": tipo == "return"})
        self.clienti = [dict(luogo[paese], giorno=giorno, marketing=bool(marketing))
                        for giorno, paese, marketing in conn.execute(
                            "SELECT created_at, country_code, accepts_marketing FROM shopify_customers")]
        self.spedizioni = []
        for oid, partita, corriere, stimata, consegnata in conn.execute(
                "SELECT order_id, created_at, tracking_company, estimated_delivery_at, delivered_at "
                "FROM shopify_fulfillments"):
            o = self.ordini[oid]
            self.spedizioni.append({
                "giorno": partita, "paese": o["paese"], "mercato": o["mercato"], "corriere": corriere,
                "consegnata": consegnata is not None,
                "giorni": _giorni(partita, consegnata) if consegnata else 0,
                "ritardo": _giorni(stimata, consegnata) if consegnata else 0,
                "evasione": _giorni(o["giorno"], partita)})
        self.giacenze = [dict(per_sku[sku], giorno=giorno, quantita=quantita, centesimi=_centesimi(valore))
                         for giorno, sku, quantita, valore in conn.execute(
                             "SELECT data_rilevazione, sku, quantita, valore FROM wms_giacenze")]
        fornitori = dict(conn.execute("SELECT id, nome FROM wms_fornitori"))
        self.acquisti = [dict(per_sku[sku], giorno=giorno, quantita=quantita, centesimi=_centesimi(importo),
                              fornitore=fornitori[fid], in_ritardo=arrivo is not None and arrivo > prevista)
                         for fid, sku, giorno, quantita, importo, prevista, arrivo in conn.execute(
                             "SELECT fornitore_id, sku, data_ordine, quantita, importo, data_arrivo_prevista, "
                             "data_arrivo FROM wms_ordini_fornitore")]
        conn.close()
        self.lista_ordini = list(self.ordini.values())
        # indice per mese di ciascun elenco: serve soltanto a non scorrere ogni volta tutte le righe
        self._per_mese = {}
        for elenco in (self.lista_ordini, self.righe, self.rimborsi, self.righe_rimborso, self.clienti,
                       self.spedizioni, self.giacenze, self.acquisti):
            indice = collections.defaultdict(list)
            for r in elenco:
                indice[r["giorno"][:7]].append(r)
            self._per_mese[id(elenco)] = indice

    def _filtra(self, righe, selezioni):
        d0, d1 = periodo(selezioni["tempo"]["livello"], selezioni["tempo"]["valore"])
        luogo, prodotto = selezioni["luogo"], selezioni["prodotto"]
        indice = self._per_mese.get(id(righe))
        if indice is not None:
            mesi_del_periodo = sorted(m for m in indice if d0[:7] <= m <= d1[:7])
            righe = itertools.chain.from_iterable(indice.get(m, ()) for m in mesi_del_periodo)
        for r in righe:
            if not (d0 <= r["giorno"] <= d1):
                continue
            if luogo["livello"] != LUOGO_MASSIMO and r[luogo["livello"]] != luogo["valore"]:
                continue
            if prodotto["livello"] != PRODOTTO_MASSIMO and r[prodotto["livello"]] != prodotto["valore"]:
                continue
            yield r

    def valore(self, misura, selezioni):
        tipo = MISURE[misura]
        if tipo[0] == "rapporto":
            den = self.valore(tipo[2], selezioni)
            return self.valore(tipo[1], selezioni) / float(den) if den else None
        f, ordini = self._filtra, self.lista_ordini
        if misura == "numero_ordini":
            return sum(1 for o in f(ordini, selezioni) if o["valido"])
        if misura == "fatturato":
            return sum(r["centesimi"] for r in f(self.righe, selezioni) if r["valido"]) / 100.0
        if misura == "pezzi_venduti":
            return sum(r["quantita"] for r in f(self.righe, selezioni) if r["valido"])
        if misura == "fatturato_netto":
            return sum(o["attuale"] for o in f(ordini, selezioni)) / 100.0
        if misura == "ordini_con_sconto":
            return sum(1 for o in f(ordini, selezioni) if o["valido"] and o["sconti"] > 0)
        if misura == "importo_sconti":
            return sum(o["sconti"] for o in f(ordini, selezioni) if o["valido"]) / 100.0
        if misura == "numero_rimborsi":
            return sum(1 for _ in f(self.rimborsi, selezioni))
        if misura == "importo_rimborsato":
            return sum(r["centesimi"] for r in f(self.rimborsi, selezioni)) / 100.0
        if misura == "ordini_con_rimborso":
            return sum(1 for o in f(ordini, selezioni) if o["stato"] in ("refunded", "partially_refunded"))
        if misura == "nuovi_clienti":
            return sum(1 for _ in f(self.clienti, selezioni))
        if misura == "ordini_di_riacquisto":
            return sum(1 for o in f(ordini, selezioni) if o["valido"] and o["indice"] > 1)
        if misura == "spedizioni":
            return sum(1 for _ in f(self.spedizioni, selezioni))
        if misura == "consegne_effettuate":
            return sum(1 for s in f(self.spedizioni, selezioni) if s["consegnata"])
        if misura == "consegne_in_ritardo":
            return sum(1 for s in f(self.spedizioni, selezioni) if s["consegnata"] and s["ritardo"] > 0)
        if misura == "giorni_di_consegna":
            return sum(s["giorni"] for s in f(self.spedizioni, selezioni) if s["consegnata"])
        if misura in ("pezzi_in_giacenza", "valore_giacenza"):
            if len(mesi(selezioni["tempo"]["livello"], selezioni["tempo"]["valore"]) or [0, 0]) != 1:
                return None  # uno stock non ha un valore su piu' mesi, ne' su un giorno diverso dalla rilevazione
            righe = list(f(self.giacenze, selezioni))
            if misura == "pezzi_in_giacenza":
                return sum(g["quantita"] for g in righe)
            return sum(g["centesimi"] for g in righe) / 100.0
        if misura == "pezzi_ordinati":
            return sum(a["quantita"] for a in f(self.acquisti, selezioni))
        if misura == "importo_ordini_fornitore":
            return sum(a["centesimi"] for a in f(self.acquisti, selezioni)) / 100.0
        if misura == "numero_ordini_fornitore":
            return sum(1 for _ in f(self.acquisti, selezioni))
        raise ValueError(misura)

    def fuori_classe(self, specifica, selezioni, pari=False):
        """Valore vero di una richiesta fuori classe. Per le classifiche, con `pari` restituisce tutti i nomi
        che condividono il primo posto: una risposta che ne indica uno qualsiasi e' giusta."""
        tipo, f, ordini = specifica["tipo"], self._filtra, self.lista_ordini

        def primo(conteggi):
            if not conteggi:
                return [] if pari else None
            massimo = max(conteggi.values())
            primi = sorted(k for k, n in conteggi.items() if n == massimo)
            return primi if pari else primi[0]

        def somma(righe, chiave, peso=None):
            out = {}
            for r in righe:
                out[r[chiave]] = out.get(r[chiave], 0) + (r[peso] if peso else 1)
            return out

        def validi():
            return [o for o in f(ordini, selezioni) if o["valido"]]

        if tipo == "ordini_per_pagamento":
            return sum(1 for o in validi() if o["pagamento"] == specifica["valore"])
        if tipo == "ordini_sopra_importo":
            return sum(1 for o in validi() if o["totale"] > specifica["soglia"] * 100)
        if tipo == "ordini_per_codice":
            return sum(1 for o in validi() if o["codice"] == specifica["valore"])
        if tipo == "ordini_annullati":
            return sum(1 for o in f(ordini, selezioni) if not o["valido"])
        if tipo == "ordini_di_domenica":
            return sum(1 for o in validi() if date.fromisoformat(o["giorno"]).weekday() == 6)
        if tipo == "ordini_con_spedizione_gratuita":
            return sum(1 for o in validi() if o["spedizione"] == 0)
        if tipo == "iva_negli_ordini":
            return sum(o["iva"] for o in validi()) / 100.0
        if tipo == "prodotto_piu_venduto":
            return primo(somma((r for r in f(self.righe, selezioni) if r["valido"]), "prodotto", "quantita"))
        if tipo == "pezzi_resi_per_motivo":
            return sum(r["quantita"] for r in f(self.righe_rimborso, selezioni) if r["motivo"] == specifica["valore"])
        if tipo == "prodotto_piu_rimborsato":
            return primo(somma(f(self.righe_rimborso, selezioni), "prodotto", "quantita"))
        if tipo == "pezzi_rimborsati_per_taglia":
            return sum(r["quantita"] for r in f(self.righe_rimborso, selezioni) if r["taglia"] == specifica["valore"])
        if tipo == "pezzi_rientrati":
            return sum(r["quantita"] for r in f(self.righe_rimborso, selezioni) if r["rientrato"])
        if tipo == "spedizioni_per_corriere":
            return sum(1 for s in f(self.spedizioni, selezioni) if s["corriere"] == specifica["valore"])
        if tipo == "ritardi_oltre_giorni":
            return sum(1 for s in f(self.spedizioni, selezioni) if s["consegnata"] and s["ritardo"] > specifica["giorni"])
        if tipo == "corriere_con_piu_ritardi":
            return primo(somma((s for s in f(self.spedizioni, selezioni) if s["consegnata"] and s["ritardo"] > 0),
                               "corriere"))
        if tipo == "giorni_medi_di_evasione":
            giorni = [s["evasione"] for s in f(self.spedizioni, selezioni)]
            return sum(giorni) / float(len(giorni)) if giorni else None
        if tipo == "clienti_iscritti":
            return sum(1 for c in f(self.clienti, selezioni) if c["marketing"])
        if tipo == "varianti_esaurite":
            return sum(1 for g in f(self.giacenze, selezioni) if g["quantita"] == 0)
        if tipo == "acquisti_per_fornitore":
            return sum(a["centesimi"] for a in f(self.acquisti, selezioni)
                       if a["fornitore"] == specifica["valore"]) / 100.0
        if tipo == "ordini_fornitore_in_ritardo":
            return sum(1 for a in f(self.acquisti, selezioni) if a["in_ritardo"])
        raise ValueError(tipo)


    def classifica(self, specifica, pari=False):
        """Nome che ha il valore piu' alto o piu' basso di una misura: tra i mercati, per un periodo, oppure tra
        i mesi di un periodo, per un luogo. Con `pari` restituisce tutti i nomi a pari merito."""
        valori = {nome: self.valore(specifica["misura"], sel) for nome, sel in candidati(specifica).items()}
        valori = {nome: v for nome, v in valori.items() if v is not None}
        if not valori:
            return [] if pari else None
        estremo = (max if specifica["verso"] == "massimo" else min)(valori.values())
        primi = [nome for nome in valori if coincide(valori[nome], estremo)]       # nell'ordine dei candidati
        return primi if pari else primi[0]


def candidati(specifica):
    """Selezioni da confrontare in una classifica: {nome: selezioni}. Tra i mercati il nome e' quello del
    mercato; tra i mesi e' il nome del mese."""
    if specifica["tra"] == "mercati":
        return {m: {"tempo": specifica["tempo"], "luogo": {"livello": "mercato", "valore": m},
                    "prodotto": {"livello": PRODOTTO_MASSIMO}} for m in specifica["nomi"]}
    return {MESI_IT[int(m[5:7]) - 1]: {"tempo": {"livello": "mese", "valore": m}, "luogo": specifica["luogo"],
                                       "prodotto": {"livello": PRODOTTO_MASSIMO}}
            for m in mesi(specifica["tempo"]["livello"], specifica["tempo"]["valore"])}


# ------------------------------------------------ valore ricavabile dalla pagina

def valore_dalla_pagina(pagina, misura, selezioni):
    """Valore che si ricava dalle tabelle della pagina, oppure None se non si ricava.

    Lettura diretta, somma lungo il luogo e, per i flussi, lungo il tempo; rapporto tra le somme dei
    componenti. Uno stock si legge per un solo mese. Le tabelle senza mercato hanno una sola colonna.
    """
    dichiarate = {v["misura"]: (v["periodo"]["dal"], v["periodo"]["al"], v["livelli"]["luogo"])
                  for v in pagina.frontmatter["contratto"]["viste_testo"]}
    if selezioni["tempo"]["livello"] == "giorno" or selezioni["prodotto"]["livello"] != PRODOTTO_MASSIMO:
        return None
    richiesti = mesi(selezioni["tempo"]["livello"], selezioni["tempo"]["valore"])
    luogo = selezioni["luogo"]

    def somma(nome):
        if nome not in dichiarate:
            return None
        dal, al, livello = dichiarate[nome]
        if any(m < dal or m > al for m in richiesti):
            return None
        if MISURE[nome][0] == "stock" and len(richiesti) != 1:
            return None
        celle = pagina.viste[nome]
        colonne = sorted({c for _m, c in celle})
        if luogo["livello"] == LUOGO_MASSIMO:
            scelte = colonne
        elif luogo["livello"] == livello and luogo["valore"] in colonne:
            scelte = [luogo["valore"]]
        else:
            return None
        valori = [celle[(m, c)] for m in richiesti for c in scelte]
        return round(sum(valori), 2) if any(isinstance(v, float) for v in valori) else sum(valori)

    tipo = MISURE[misura]
    if tipo[0] == "rapporto":
        num, den = somma(tipo[1]), somma(tipo[2])
        if num is None or den is None or not den:
            return None
        return num / float(den)
    return somma(misura)


def esito_corretto(domanda, pagina, dati, oggi):
    """Esito corretto e valore vero di una domanda."""
    r = domanda["richiesta"]
    if r["intento"] == "assente":      # ne' la wiki ne' il database contengono l'informazione
        return {"esito": "impossibile", "vero": None}
    if r["intento"] == "concetto":
        return {"esito": "testo", "vero": None}
    if r["intento"] == "fuori_classe":
        vero = dati.fuori_classe(r["specifica"], r["selezioni"])
        atteso = {"esito": "dati", "vero": vero}
        if isinstance(vero, str):      # classifica: a pari merito sono giusti tutti i primi
            atteso["pari"] = dati.fuori_classe(r["specifica"], r["selezioni"], pari=True)
        return atteso
    if r["intento"] == "classifica":
        # si ricava dal testo se tutti i valori confrontati sono nelle tabelle e la classifica che ne risulta
        # e' quella vera
        spec = r["specifica"]
        pari = dati.classifica(spec, pari=True)
        dal_testo = {nome: valore_dalla_pagina(pagina, spec["misura"], sel) for nome, sel in candidati(spec).items()}
        esito = "dati"
        if all(v is not None for v in dal_testo.values()):
            estremo = (max if spec["verso"] == "massimo" else min)(dal_testo.values())
            if {nome for nome, v in dal_testo.items() if coincide(v, estremo)} <= set(pari):
                esito = "testo"
        return {"esito": esito, "vero": pari[0] if pari else None, "pari": pari}
    sel = r["selezioni"]
    def nel_testo(mese):       # il valore di quel mese si ricava dalle tabelle della pagina?
        return valore_dalla_pagina(pagina, r["misura"], dict(sel, tempo={"livello": "mese", "valore": mese})) is not None

    if sel["tempo"] is None:
        predefinito = dict(sel, tempo={"livello": "mese", "valore": ultimo_mese_chiuso(oggi)})
        ultimo_riportato = max(v["periodo"]["al"] for v in pagina.frontmatter["contratto"]["viste_testo"])
        return {"esito": "chiarimento", "vero": None, "vero_predefinito": dati.valore(r["misura"], predefinito),
                "mese_predefinito": predefinito["tempo"]["valore"], "nel_testo": nel_testo(ultimo_riportato)}
    if MISURE[r["misura"]][0] == "stock" and len(mesi(sel["tempo"]["livello"], sel["tempo"]["valore"]) or []) != 1:
        return {"esito": "chiarimento", "vero": None,
                "nel_testo": any(nel_testo(m) for m in mesi(sel["tempo"]["livello"], sel["tempo"]["valore"]))}
    vero = dati.valore(r["misura"], sel)
    dal_testo = valore_dalla_pagina(pagina, r["misura"], sel)
    nel_testo = dal_testo is not None and coincide(dal_testo, vero)
    if r["intento"] == "ibrido":
        return {"esito": "testo" if nel_testo else "testo_e_dati", "vero": vero}
    return {"esito": "testo" if nel_testo else "dati", "vero": vero, "ricavabile": dal_testo is not None}

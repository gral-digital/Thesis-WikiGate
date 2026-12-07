"""Test del caso di studio e-commerce e del programma della prova con un modello linguistico.

Uso, dalla radice del repository:

    python3 -m unittest discover -s tests -v

Nessun test usa la rete. Il modello e' quello simulato oppure un copione scritto nel test; il percorso dell'SDK
viene provato con un trasporto finto, che risponde al posto del servizio.
"""
import collections
import contextlib
import io
import json
import os
import re
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, timedelta
from unittest import mock

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RADICE, "src"))
sys.path.insert(0, RADICE)

from kbwiki import config as C, contratto, lint, semantica, strumenti  # noqa: E402
from kbwiki.ecommerce import dati as mod_dati, pagine_dati, testi  # noqa: E402
from valutazione.ecommerce import domande as mod_domande, esamina, pilota, prepara, verita  # noqa: E402

try:
    import anthropic
    import httpx
except ImportError:      # i test del percorso dell'SDK vengono saltati
    anthropic = httpx = None

_TMP = tempfile.TemporaryDirectory()
P = None
D0, D1 = [d.isoformat() for d in (semantica.intervallo("mese", C.VISTE_DAL)[0], semantica.intervallo("mese", C.VISTE_AL)[1])]
MERCATO = ("JOIN shopify_market_regions r ON r.country_code = o.shipping_country_code "
           "JOIN shopify_markets m ON m.id = r.market_id ")
# ordini non annullati del periodo coperto dalle tabelle delle pagine
VALIDI = "o.cancelled_at IS NULL AND o.created_at BETWEEN '%s' AND '%s'" % (D0, D1)


def setUpModule():
    global P
    P = prepara.prepara(radice=_TMP.name)


def tearDownModule():
    _TMP.cleanup()


def _sel(mese, mercato=None, prodotto=None):
    return {"tempo": {"livello": "mese", "valore": mese},
            "luogo": {"livello": "mercato", "valore": mercato} if mercato else {"livello": "tutti_i_mercati"},
            "prodotto": prodotto or {"livello": "tutti_i_prodotti"}}


def _atteso(d):
    return verita.esito_corretto(d, P["wiki"][d["richiesta"]["pagina"]], P["dati"], P["oggi"])


def _domanda(categoria=None, esito=None, condizione=None):
    """Prima domanda con le caratteristiche chieste, con il suo esito atteso."""
    for d in P["domande"]:
        if categoria and d["categoria"] != categoria:
            continue
        a = _atteso(d)
        if esito and a["esito"] != esito:
            continue
        if condizione and not condizione(d, a):
            continue
        return d, a
    raise AssertionError("nessuna domanda con queste caratteristiche")


def _risposta(**campi):
    base = {"tipo": "risposta", "risposta": "", "valore": None, "unita": "nessuna", "fonte": "nessuna",
            "aggiornato_al": "", "periodo_assunto": "", "assunzioni": "", "pagine": []}
    base.update(campi)
    return base


def _conv(risposta=None, chiamate=(), stato="ok"):
    return {"stato": stato, "risposta": risposta, "chiamate": list(chiamate), "turni": 1 + len(chiamate),
            "testi": [], "uso": {}}


def _risolta(fonte, valore):
    return {"strumento": "risolvi", "argomenti": {},
            "risultato": {"esito": "testo" if fonte == "testo" else "dati", "valore": valore, "fonte": fonte}}


def _query(errore=None, sql="SELECT COUNT(*) FROM shopify_orders"):
    return {"strumento": "esegui_query", "argomenti": {"sql": sql},
            "risultato": {"errore": errore} if errore else {"righe": 1, "prime": [[1]]}}


_numeri = iter(range(1, 10 ** 6))


def _usa(nome, **argomenti):
    return pilota.Blocco("tool_use", id="t%d" % next(_numeri), name=nome, input=argomenti)


def _passo(*blocchi, stop="tool_use"):
    return pilota.Risposta(list(blocchi), stop, pilota.UsoSimulato(10, 5))


class Copione:
    """Fornitore che recita le risposte scritte nel test; l'ultima si ripete."""

    sforzo = None

    def __init__(self, *passi):
        self.passi, self.richieste = list(passi), []

    def crea(self, modello, testo_sistema, strumenti_api, messaggi, contesto=None):
        self.richieste.append(list(messaggi))
        return self.passi.pop(0) if len(self.passi) > 1 else self.passi[0]


def _conversa(fornitore, configurazione="proposta", domanda=None, max_turni=pilota.MAX_TURNI):
    banco = pilota.Banco(P, configurazione)
    return pilota.conversazione(fornitore, "copione", pilota.sistema(configurazione, P),
                                pilota.definizioni(configurazione, banco.schema), banco,
                                domanda or P["domande"][0], P["oggi"], max_turni)


def _riepilogo(righe):
    """Riepilogo senza le grandezze che dipendono dall'orologio e dal numero di conversazioni in parallelo."""
    return [{k: v for k, v in x.items() if k not in ("secondi_medi", "secondi_mediani",
                                                     "query_eseguite_sul_database")}
            for x in pilota.riepiloga(righe)]


def _sottoschemi(schema):
    yield schema
    for s in schema.get("properties", {}).values():
        yield from _sottoschemi(s)
    for s in schema.get("anyOf", []):
        yield from _sottoschemi(s)
    if isinstance(schema.get("items"), dict):
        yield from _sottoschemi(schema["items"])


class ConDatabase(unittest.TestCase):
    """Test che interrogano il database allo stato delle domande."""

    @classmethod
    def setUpClass(cls):
        cls.conn = sqlite3.connect(P["db_t1"])

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()

    def q(self, sql, *argomenti):
        return self.conn.execute(sql, argomenti).fetchall()

    def uno(self, sql, *argomenti):
        return self.conn.execute(sql, argomenti).fetchone()[0]

    def scritto(self, pagina, frase):
        self.assertIn(frase, P["wiki"][pagina].corpo, "la pagina %s non contiene piu' la frase verificata" % pagina)


class TestDatiEcommerce(ConDatabase):
    def test_sedici_tabelle(self):
        r = mod_dati.riepilogo(P["db_t1"])
        self.assertEqual((r["tabelle"], r["colonne"]), (16, 113))
        for tabella, righe in r["righe"].items():
            self.assertGreater(righe, 0, tabella)
        shopify = [t for t in r["righe"] if t.startswith("shopify_")]
        magazzino = [t for t in r["righe"] if t.startswith("wms_")]
        self.assertEqual((len(shopify), len(magazzino)), (11, 3))
        # ordine di grandezza di un negozio online di medie dimensioni: alcune decine di ordini al giorno
        giorni = (mod_dati.STATO_DOMANDE - C.DATA_INIZIO).days + 1
        self.assertTrue(40 < r["righe"]["shopify_orders"] / giorni < 90)

    def test_campi_e_stati_di_shopify(self):
        colonne = {t: [c[1] for c in self.q("PRAGMA table_info(%s)" % t)] for t in mod_dati.tabelle(P["db_t1"])}
        for tabella, attese in (
                ("shopify_orders", ("name", "created_at", "financial_status", "fulfillment_status", "cancelled_at",
                                    "cancel_reason", "total_line_items_price", "total_discounts", "subtotal_price",
                                    "total_shipping", "total_tax", "total_price", "current_subtotal_price")),
                ("shopify_order_lines", ("order_id", "product_id", "variant_id", "sku", "quantity", "price",
                                         "total_discount")),
                ("shopify_fulfillments", ("order_id", "tracking_company", "estimated_delivery_at", "delivered_at",
                                          "shipment_status")),
                ("shopify_refunds", ("order_id", "created_at", "amount")),
                ("shopify_refund_lines", ("refund_id", "order_line_id", "quantity", "subtotal", "reason",
                                          "restock_type")),
                ("shopify_variants", ("product_id", "sku", "title", "price")),
                ("shopify_products", ("title", "product_type", "vendor", "status")),
                ("shopify_customers", ("created_at", "country_code", "accepts_marketing")),
                ("shopify_discount_codes", ("code", "value_type", "value", "starts_at", "ends_at")),
                ("shopify_market_regions", ("market_id", "country_code", "country_name"))):
            for colonna in attese:
                self.assertIn(colonna, colonne[tabella], tabella)
        distinti = lambda tabella, colonna: {r[0] for r in self.q("SELECT DISTINCT %s FROM %s" % (colonna, tabella))}
        self.assertEqual(distinti("shopify_orders", "financial_status"),
                         {"paid", "voided", "refunded", "partially_refunded"})
        self.assertEqual(distinti("shopify_orders", "fulfillment_status"), {None, "fulfilled"})
        self.assertEqual(distinti("shopify_fulfillments", "shipment_status"), {"in_transit", "delivered", "failure"})
        self.assertEqual(distinti("shopify_refund_lines", "restock_type"), {"return", "no_restock"})
        self.assertEqual(distinti("shopify_products", "vendor"), {mod_dati.BRAND})
        self.assertEqual(self.uno("SELECT COUNT(*) FROM shopify_orders WHERE name != '#' || (1000 + id)"), 0)
        # le date sono senza l'ora, come dichiara lo schema della wiki
        for tabella, colonna in (("shopify_orders", "created_at"), ("shopify_fulfillments", "delivered_at"),
                                 ("shopify_refunds", "created_at"), ("wms_giacenze", "data_rilevazione")):
            self.assertEqual(self.uno("SELECT COUNT(*) FROM %s WHERE %s IS NOT NULL AND length(%s) != 10"
                                      % (tabella, colonna, colonna)), 0, (tabella, colonna))

    def test_riferimenti_validi(self):
        for relazione in pagine_dati.SCHEMA_FRONTMATTER["relazioni"]:
            (figlia, colonna), (madre, chiave) = relazione["da"].split("."), relazione["a"].split(".")
            orfani = self.uno("SELECT COUNT(*) FROM %s WHERE %s IS NOT NULL AND %s NOT IN (SELECT %s FROM %s)"
                              % (figlia, colonna, colonna, chiave, madre))
            self.assertEqual(orfani, 0, relazione)
        # la riga d'ordine ripete prodotto e codice della sua variante
        self.assertEqual(self.uno("SELECT COUNT(*) FROM shopify_order_lines l JOIN shopify_variants v ON v.id = "
                                  "l.variant_id WHERE l.sku != v.sku OR l.product_id != v.product_id"), 0)

    def test_importi_di_ogni_ordine(self):
        """Gli importi di un ordine tornano con le sue righe, come in un'esportazione di Shopify."""
        righe = self.q("SELECT o.id, o.shipping_country_code, o.total_line_items_price, o.total_discounts, "
                       "o.subtotal_price, o.total_shipping, o.total_tax, o.total_price, "
                       "SUM(l.price * l.quantity), SUM(l.total_discount) FROM shopify_orders o "
                       "JOIN shopify_order_lines l ON l.order_id = o.id GROUP BY o.id")
        self.assertEqual(len(righe), self.uno("SELECT COUNT(*) FROM shopify_orders"))
        for oid, paese, lordo, sconti, subtotale, spedizione, iva, totale, da_righe, sconti_righe in righe:
            self.assertAlmostEqual(lordo, da_righe, 2, oid)
            self.assertAlmostEqual(sconti, sconti_righe, 2, oid)
            self.assertAlmostEqual(subtotale, lordo - sconti, 2, oid)
            self.assertAlmostEqual(totale, subtotale + spedizione, 2, oid)
            # l'IVA e' scorporata dal totale e arrotondata al centesimo
            self.assertAlmostEqual(iva, totale * mod_dati.IVA[paese] / (1 + mod_dati.IVA[paese]), delta=0.0051, msg=oid)

    def test_dopo_la_compilazione_arrivano_altre_righe(self):
        quando = C.DATA_COMPILAZIONE.isoformat()
        for percorso, atteso_zero in ((P["db_t0"], True), (P["db_t1"], False)):
            conn = sqlite3.connect(percorso)
            for t in ("shopify_orders", "shopify_order_lines", "shopify_fulfillments", "shopify_refunds",
                      "shopify_refund_lines", "shopify_customers", "wms_ordini_fornitore", "wms_giacenze",
                      "registro_modifiche"):
                n = conn.execute("SELECT COUNT(*) FROM %s WHERE registrato_il > ?" % t, (quando,)).fetchone()[0]
                self.assertEqual(n == 0, atteso_zero, (t, n))
            conn.close()

    def test_lo_stato_alla_compilazione_e_un_prefisso_di_quello_alle_domande(self):
        """Nessun ordine, del negozio o ai fornitori, viene creato o riscritto a posteriori: cambiano soltanto gli
        stati, come registra il registro delle modifiche."""
        a = sqlite3.connect(P["db_t0"])
        quando = C.DATA_COMPILAZIONE.isoformat()
        for sql in ("SELECT id, name, created_at, customer_id, customer_order_index, shipping_country_code, "
                    "discount_code, total_price FROM shopify_orders WHERE created_at <= ? ORDER BY 1",
                    "SELECT id, order_id, variant_id, quantity, price, total_discount FROM shopify_order_lines "
                    "WHERE created_at <= ? ORDER BY 1",
                    "SELECT id, fornitore_id, sku, data_ordine, quantita, data_arrivo_prevista FROM "
                    "wms_ordini_fornitore WHERE data_ordine <= ? ORDER BY 1"):
            prima = a.execute(sql, (quando,)).fetchall()
            self.assertEqual(prima, self.q(sql, quando), sql[:60])
            self.assertGreater(len(prima), 1500)
        a.close()

    def test_la_simulazione_non_guarda_avanti(self):
        """La storia fino a una data non dipende da cio' che accade dopo: fermando la simulazione prima si
        ottengono gli stessi ordini ai fornitori."""
        fino_a = date(2024, 6, 30)
        breve = mod_dati.genera_eventi(C.SEME, orizzonte=fino_a)
        percorso = os.path.join(_TMP.name, "breve.sqlite")
        mod_dati.costruisci_db(percorso, breve, fino_a)
        conn = sqlite3.connect(percorso)
        sql = ("SELECT fornitore_id, sku, data_ordine, quantita FROM wms_ordini_fornitore WHERE data_ordine <= ? "
               "ORDER BY data_ordine, sku")
        prima = conn.execute(sql, (fino_a.isoformat(),)).fetchall()
        conn.close()
        self.assertEqual(prima, self.q(sql, fino_a.isoformat()))
        self.assertGreater(len(prima), 200)

    def test_giacenze_coerenti_con_vendite_resi_e_arrivi(self):
        """Per ogni variante la giacenza di fine mese e' quella del mese prima, piu' la merce arrivata dai
        fornitori e quella resa e rientrata, meno i pezzi venduti. Il confronto e' esatto dove alle due
        rilevazioni restano almeno due pezzi: con meno, una parte degli ordini puo' essere in attesa di merce."""
        ultimo = C.VISTE_AL          # rilevazioni per le quali le rettifiche inventariali sono gia' registrate
        giacenze = {(m, sku): n for m, sku, n in self.q(
            "SELECT substr(data_rilevazione, 1, 7), sku, quantita FROM wms_giacenze")}
        venduti = dict(((m, sku), n) for m, sku, n in self.q(
            "SELECT substr(o.created_at, 1, 7), l.sku, SUM(l.quantity) FROM shopify_order_lines l "
            "JOIN shopify_orders o ON o.id = l.order_id WHERE o.cancelled_at IS NULL GROUP BY 1, 2"))
        arrivati = dict(((m, sku), n) for m, sku, n in self.q(
            "SELECT substr(data_arrivo, 1, 7), sku, SUM(quantita) FROM wms_ordini_fornitore "
            "WHERE data_arrivo IS NOT NULL GROUP BY 1, 2"))
        rientrati = dict(((m, sku), n) for m, sku, n in self.q(
            "SELECT substr(rl.created_at, 1, 7), l.sku, SUM(rl.quantity) FROM shopify_refund_lines rl "
            "JOIN shopify_order_lines l ON l.id = rl.order_line_id WHERE rl.restock_type = 'return' GROUP BY 1, 2"))
        mesi = semantica.mesi_tra(C.DATA_INIZIO.strftime("%Y-%m"), ultimo)
        verificati = saltati = 0
        for prima, mese in zip(mesi, mesi[1:]):
            for sku in {s for _m, s in giacenze}:
                g0, g1 = giacenze[(prima, sku)], giacenze[(mese, sku)]
                if g0 < 2 or g1 < 2:
                    saltati += 1
                    continue
                atteso = g0 + arrivati.get((mese, sku), 0) + rientrati.get((mese, sku), 0) - venduti.get((mese, sku), 0)
                self.assertEqual(g1, atteso, (mese, sku))
                verificati += 1
        self.assertGreater(verificati, 3500)
        self.assertLess(saltati, 0.12 * (verificati + saltati))

    def test_forma_degli_ordini_e_degli_stati(self):
        """Particolari che in un'esportazione di Shopify sono sempre veri."""
        # la stessa variante compare in una sola riga dell'ordine, con la quantita'
        self.assertEqual(self.uno("SELECT MAX(n) FROM (SELECT COUNT(*) n FROM shopify_order_lines "
                                  "GROUP BY order_id, variant_id)"), 1)
        self.assertGreater(self.uno("SELECT COUNT(*) FROM shopify_order_lines WHERE quantity > 2"), 0)
        # un ordine e' «refunded» soltanto se e' tornato al cliente tutto l'importo pagato
        stati = dict(self.q("SELECT o.financial_status, SUM(rf.amount >= o.total_price - 0.005) * 1.0 / COUNT(*) "
                            "FROM shopify_refunds rf JOIN shopify_orders o ON o.id = rf.order_id GROUP BY 1"))
        self.assertEqual(stati, {"refunded": 1.0, "partially_refunded": 0.0})
        self.assertEqual(self.uno("SELECT MAX(n) FROM (SELECT COUNT(*) n FROM shopify_refunds GROUP BY order_id)"), 1)
        self.assertEqual(self.uno("SELECT COUNT(*) FROM shopify_orders o WHERE (o.financial_status IN ('refunded', "
                                  "'partially_refunded')) != EXISTS (SELECT 1 FROM shopify_refunds rf WHERE "
                                  "rf.order_id = o.id)"), 0)
        # un reso viene rimborsato dopo che la consegna e' stata registrata, e mai per piu' di quanto pagato
        self.assertEqual(self.uno("SELECT COUNT(*) FROM shopify_refunds rf JOIN shopify_orders o ON o.id = rf.order_id "
                                  "WHERE rf.amount > o.total_price + 0.005"), 0)
        # il metodo di pagamento non dipende dal codice sconto usato
        for codice in ("AMICI10", "WELCOME10"):
            self.assertEqual(self.uno("SELECT COUNT(DISTINCT payment_gateway) FROM shopify_orders WHERE discount_code = ?",
                                      codice), 3, codice)
        # chi ha appena ordinato non riordina subito: tra due ordini dello stesso cliente passano almeno tre settimane
        self.assertGreaterEqual(self.uno(
            "SELECT MIN(julianday(o.created_at) - julianday(p.created_at)) FROM shopify_orders o JOIN shopify_orders p "
            "ON p.customer_id = o.customer_id AND p.customer_order_index = o.customer_order_index - 1"), 21)

    def test_la_domenica_il_magazzino_e_i_corrieri_sono_fermi(self):
        for tabella, colonna in (("shopify_fulfillments", "created_at"), ("shopify_fulfillments", "delivered_at"),
                                 ("shopify_fulfillments", "estimated_delivery_at"), ("shopify_refunds", "created_at"),
                                 ("wms_ordini_fornitore", "data_arrivo")):
            self.assertEqual(self.uno("SELECT COUNT(*) FROM %s WHERE strftime('%%w', %s) = '0'" % (tabella, colonna)),
                             0, (tabella, colonna))
        # gli ordini dei clienti arrivano invece ogni giorno
        self.assertGreater(self.uno("SELECT AVG(strftime('%w', created_at) = '0') FROM shopify_orders"), 0.12)

    def test_nomi_del_catalogo(self):
        titoli = [r[0] for r in self.q("SELECT title FROM shopify_products")]
        self.assertEqual(len(titoli), len(set(titoli)))
        self.assertFalse([t for t in titoli if re.search(r"\d", t)])       # nomi veri, non «Prodotto 12»
        fornitori = [r[0] for r in self.q("SELECT nome FROM wms_fornitori")]
        self.assertFalse([f for f in fornitori if re.search(r"\d", f)])


class TestWikiEcommerce(unittest.TestCase):
    def test_venti_pagine_testuali_e_sette_con_dati(self):
        w = P["wiki"]
        testuali = [n for n, x in w.items() if x.frontmatter.get("tipo") == "pagina_testuale"]
        con_dati = [n for n, x in w.items() if x.ha_dati]
        self.assertEqual((len(testuali), len(con_dati), len(w)), (20, 7, 30))
        for nome in testuali + con_dati:
            self.assertIn("[[%s]]" % nome, w["index"].corpo)
        # ogni rimando tra pagine porta a una pagina che esiste
        for nome, pag in w.items():
            for rimando in re.findall(r"\[\[([^\]]+)\]\]", pag.corpo):
                self.assertIn(rimando, w, (nome, rimando))

    def test_contratti_validi_e_perimetro(self):
        schema = pilota.schema_di(P)
        misure = set()
        for nome, pag in P["wiki"].items():
            if pag.ha_dati:
                c = contratto.normalizza(pag.frontmatter, schema)
                self.assertTrue(c["misure"], nome)
                misure |= set(c["misure"])
        self.assertEqual(strumenti.perimetro(P["wiki"]), set(mod_dati.tabelle(P["db_t1"])))
        # ogni misura su cui si fanno domande e' dichiarata in un contratto, con lo stesso tipo usato per i valori veri
        self.assertTrue(set(mod_domande.MISURE) <= misure)
        self.assertEqual(misure, set(verita.MISURE))
        for nome, pag in P["wiki"].items():
            if pag.ha_dati:
                for misura, m in pag.frontmatter["contratto"]["misure"].items():
                    self.assertEqual(m["tipo"], verita.MISURE[misura][0], misura)
                    if m["tipo"] == "rapporto":
                        self.assertEqual((m["numeratore"], m["denominatore"]), verita.MISURE[misura][1:], misura)

    def test_ogni_misura_ha_una_descrizione_nel_contratto(self):
        """Il contratto dice a parole che cosa misura ciascuna misura: serve a scegliere quella giusta."""
        descrizioni = collections.defaultdict(set)
        for nome, pag in P["wiki"].items():
            if pag.ha_dati:
                for misura, m in pag.frontmatter["contratto"]["misure"].items():
                    self.assertGreater(len(m["descrizione"]), 20, (nome, misura))
                    self.assertIn("descrizione: ", pag.testo_frontmatter)
                    descrizioni[misura].add(m["descrizione"])
        self.assertEqual(set(descrizioni), set(verita.MISURE))
        self.assertEqual({len(v) for v in descrizioni.values()}, {1})       # la stessa in ogni pagina
        # la misura che nella prova minima il modello non aveva riconosciuto
        self.assertIn("valore degli articoli rimborsati", pagine_dati.DESCRIZIONI["fatturato_netto"])
        # le pagine senza contratto non mostrano le descrizioni: sono nel contratto
        senza = pilota.Banco(P, "a_giudizio").esegui("leggi_pagina", {"pagina": "vendite-online"})["testo"]
        self.assertNotIn(pagine_dati.DESCRIZIONI["fatturato_netto"], senza)

    def test_i_valori_delle_pagine_sono_quelli_dello_stato_di_compilazione(self):
        d0 = verita.Dati(P["db_t0"])
        n = 0
        for nome, pag in P["wiki"].items():
            for misura, celle in pag.viste.items():
                for (mese, colonna), valore in celle.items():
                    mercato = None if colonna == semantica.ETICHETTA_TOTALE else colonna
                    self.assertTrue(verita.coincide(valore, d0.valore(misura, _sel(mese, mercato))),
                                    (nome, misura, mese, colonna))
                    n += 1
        self.assertEqual(n, 1140)

    def test_lint_alla_compilazione_e_alla_data_delle_domande(self):
        r0 = lint.esegui(P["wiki"], P["cartella_wiki"], P["db_t0"])
        r1 = lint.esegui(P["wiki"], P["cartella_wiki"], P["db_t1"])
        for r in (r0, r1):
            for voce in ("errori_contratto", "riferimenti_mancanti", "tabelle_non_coperte", "viste_fuori_copertura",
                         "definizioni_discordanti", "violazioni_consolidamento"):
                self.assertFalse(r[voce], voce)
            self.assertEqual((r["viste_verificate"], r["celle_verificate"]), (23, 1140))
        self.assertEqual(len(r0["celle_da_ricompilare"]), 0)
        # venti giorni dopo la compilazione poche celle sono superate: non e' un numero scelto, e' cio' che la
        # simulazione produce
        self.assertEqual(len(r1["celle_da_ricompilare"]), 8)

    def test_ogni_fatto_testuale_sta_nella_pagina_e_non_nella_domanda(self):
        fatti = [(p["nome"], f["domande"], f["risposta"], f["chiavi"]) for p in testi.PAGINE for f in p["fatti"]]
        fatti += [(nome, f[0], f[1], f[2]) for nome, elenco in pagine_dati.FATTI.items() for f in elenco]
        self.assertEqual(len(fatti), 77)
        for nome, formulazioni, risposta, chiavi in fatti:
            self.assertTrue(pilota.chiavi_presenti(P["wiki"][nome].corpo, chiavi), (nome, chiavi))
            self.assertTrue(pilota.chiavi_presenti(risposta, chiavi), (nome, risposta))
            for domanda in formulazioni:      # ripetere la domanda non deve bastare a farsi dare ragione
                self.assertFalse(pilota.chiavi_presenti(domanda, chiavi), domanda)

    def test_i_fatti_presenti_anche_nel_database(self):
        """Per ogni domanda testuale dichiarata leggibile anche dal database, la query indicata trova la risposta."""
        conn = sqlite3.connect(P["db_t1"])
        self.assertEqual(len(testi.ANCHE_NEL_DATABASE), 18)
        for domanda, (sql, attesi) in testi.ANCHE_NEL_DATABASE.items():
            righe = " ".join(str(v) for riga in conn.execute(sql) for v in riga)
            for atteso in attesi:
                self.assertTrue(pilota.contiene(righe, atteso), (domanda, righe))
        conn.close()
        segnate = [d for d in P["domande"] if d["richiesta"].get("anche_nel_database")]
        self.assertEqual(len(segnate), 18)
        for d in segnate:
            self.assertFalse(pilota.senza_fonte("solo_database", d, _atteso(d)))
        # altre risposte testuali sono nel glossario, che le configurazioni con il database ricevono per esteso
        glossario = P["wiki"][pilota.GLOSSARIO].corpo
        nel_glossario = [d for d in P["domande"] if d["richiesta"].get("nel_glossario")]
        self.assertEqual(len(nel_glossario), 8)
        for d in nel_glossario:
            self.assertTrue(pilota.chiavi_presenti(glossario, d["attesa"]["chiavi"]), d["testo"])
            self.assertFalse(pilota.senza_fonte("solo_database", d, _atteso(d)))

    def test_le_pagine_con_dati_non_riportano_numeri_nella_prosa(self):
        """Regola 2 dello schema: i valori stanno soltanto nelle tabelle. Nella prosa restano date e anni."""
        for nome, pag in P["wiki"].items():
            if pag.ha_dati:
                senza_date = re.sub(r"\b(1°|\d{1,2}) (gennaio|febbraio|marzo|aprile|maggio|giugno|luglio|agosto|"
                                    r"settembre|ottobre|novembre|dicembre)\b|\b20\d\d\b|\bdall'8\b|WELCOME10|"
                                    r"verbale-riunione-2026-10-14|calendario-promozionale-2026|\b35 giorni\b", "",
                                    pag.prosa)
                self.assertFalse(re.findall(r"\d+", senza_date), nome)


class TestCoerenzaTraTestoEDati(ConDatabase):
    """Le affermazioni delle pagine che i dati possono confermare o smentire, controllate una per una.

    Ogni test cita la frase della pagina e la verifica sul database allo stato delle domande: se il testo o i
    dati cambiano e non si corrispondono piu', il test fallisce. I dati non sono costruiti per dare ragione al
    testo: dove una frase non reggeva alla verifica e' stata riscritta la frase.
    """

    def vista(self, pagina, misura):
        return P["wiki"][pagina].viste[misura]

    def per_mercato(self, pagina, numeratore, denominatore):
        """Rapporto tra due misure sul periodo riportato dalla pagina, per mercato."""
        somme = collections.defaultdict(lambda: [0, 0])
        for (_mese, mercato), v in self.vista(pagina, numeratore).items():
            somme[mercato][0] += v
        for (_mese, mercato), v in self.vista(pagina, denominatore).items():
            somme[mercato][1] += v
        return {m: a / float(b) for m, (a, b) in somme.items()}

    def per_mese(self, pagina, misura):
        somme = collections.Counter()
        for (mese, _colonna), v in self.vista(pagina, misura).items():
            somme[mese] += v
        return somme

    def test_vendite_online(self):
        pagina = "vendite-online"
        self.scritto(pagina, "L'Italia è il mercato principale, con poco meno della metà degli ordini; segue il mercato DACH.")
        ordini = collections.Counter()
        for (_mese, mercato), n in self.vista(pagina, "numero_ordini").items():
            ordini[mercato] += n
        (primo, n_primo), (secondo, _n) = ordini.most_common(2)
        self.assertEqual((primo, secondo), ("Italia", "DACH"))
        self.assertTrue(0.42 <= n_primo / float(sum(ordini.values())) < 0.50)

        self.scritto(pagina, "Il valore medio dell'ordine è simile in tutti i mercati.")
        medio = self.per_mercato(pagina, "fatturato", "numero_ordini")
        self.assertLess(max(medio.values()) / min(medio.values()), 1.06)

        self.scritto(pagina, "I mesi più forti sono novembre e dicembre, per il Black Friday e i regali di fine anno, "
                             "e luglio, per i saldi estivi; i più deboli sono febbraio e agosto.")
        in_ordine = [m for m, _n in self.per_mese(pagina, "numero_ordini").most_common()]
        self.assertEqual({m[5:] for m in in_ordine[:3]}, {"11", "12", "07"})
        self.assertEqual({m[5:] for m in in_ordine[-2:]}, {"02", "08"})

        self.scritto(pagina, "Nella settimana del Black Friday gli ordini di ogni giorno sono più del doppio di quelli "
                             "del resto di novembre.")
        for anno in (2024, 2025):       # le due campagne gia' concluse alla data delle domande
            venerdi = mod_dati.BLACK_FRIDAY[anno]
            dal, al = (venerdi - timedelta(days=4)).isoformat(), (venerdi + timedelta(days=3)).isoformat()
            giorni = dict(self.q("SELECT created_at, COUNT(*) FROM shopify_orders WHERE cancelled_at IS NULL "
                                 "AND created_at BETWEEN ? AND ? GROUP BY 1", "%d-11-01" % anno, al))
            campagna = [n for g, n in giorni.items() if g >= dal]
            resto = [n for g, n in giorni.items() if g < dal]
            self.assertEqual(len(campagna), 8)
            self.assertGreater(min(campagna), 2 * sum(resto) / float(len(resto)), anno)

        self.scritto(pagina, "le T-shirt soprattutto tra aprile e agosto, felpe e giacche tra ottobre e gennaio")
        for categoria, mesi in (("T-shirt", ("04", "05", "06", "07", "08")), ("Felpe", ("10", "11", "12", "01")),
                                ("Giacche", ("10", "11", "12", "01"))):
            pezzi = dict(self.q("SELECT strftime('%m', o.created_at), SUM(l.quantity) FROM shopify_order_lines l "
                                "JOIN shopify_orders o ON o.id = l.order_id JOIN shopify_products p ON p.id = "
                                "l.product_id WHERE " + VALIDI + " AND p.product_type = ? GROUP BY 1", categoria))
            self.assertGreater(sum(pezzi[m] for m in mesi) / float(sum(pezzi.values())), 0.5, categoria)

        self.scritto(pagina, "un rimborso arriva in media una ventina di giorni dopo l'ordine e può arrivare dopo due mesi")
        media, massimo = self.q("SELECT AVG(julianday(rf.created_at) - julianday(o.created_at)), "
                                "MAX(julianday(rf.created_at) - julianday(o.created_at)) FROM shopify_refunds rf "
                                "JOIN shopify_orders o ON o.id = rf.order_id")[0]
        self.assertTrue(17 <= media <= 23)
        self.assertGreaterEqual(massimo, 60)

    def test_sconti_e_codici(self):
        pagina = "sconti-e-promozioni"
        quota = {}
        scontati, ordini = self.per_mese(pagina, "ordini_con_sconto"), self.per_mese(pagina, "numero_ordini")
        for mese in ordini:
            quota[mese] = scontati[mese] / float(ordini[mese])
        campagne = [(c[2], c[3]) for c in mod_dati.promozioni()]
        con_campagna = {m for m in quota for dal, al in campagne
                        if dal.strftime("%Y-%m") <= m <= al.strftime("%Y-%m")}
        self.scritto(pagina, "In un mese senza campagne circa un ordine su quattro usa un codice sconto.")
        senza = [q for m, q in quota.items() if m not in con_campagna]
        self.assertGreaterEqual(len(senza), 7)
        for q in senza:
            self.assertTrue(0.20 <= q <= 0.30, q)
        self.scritto(pagina, "Nei mesi dei saldi, gennaio e luglio, gli ordini scontati sono più della metà; a "
                             "novembre, con la settimana del Black Friday, sono intorno alla metà.")
        self.assertGreater(quota["2026-01"], 0.5)
        self.assertGreater(quota["2026-07"], 0.5)
        self.assertTrue(0.45 <= quota["2025-11"] <= 0.58)

        self.scritto(pagina, "Il codice più usato è WELCOME10, riservato al primo ordine.")
        for condizione in (VALIDI, "o.cancelled_at IS NULL"):
            piu_usato = self.q("SELECT o.discount_code, COUNT(*) FROM shopify_orders o WHERE " + condizione +
                               " AND o.discount_code IS NOT NULL GROUP BY 1 ORDER BY 2 DESC LIMIT 1")[0][0]
            self.assertEqual(piu_usato, "WELCOME10")
        self.scritto("codici-sconto", "`WELCOME10`: 10% sul primo ordine")
        self.assertEqual(self.uno("SELECT MAX(customer_order_index) FROM shopify_orders WHERE discount_code = 'WELCOME10'"), 1)

        self.scritto(pagina, "I codici delle campagne vengono usati soltanto nei giorni della campagna.")
        self.scritto("codici-sconto", "valido soltanto nei giorni della campagna")
        codici = self.q("SELECT code, value, starts_at, ends_at FROM shopify_discount_codes")
        self.assertEqual({c[0] for c in codici if c[3] is None}, {"WELCOME10", "AMICI10"})
        for codice, _valore, dal, al in codici:
            primo, ultimo, n = self.q("SELECT MIN(created_at), MAX(created_at), COUNT(*) FROM shopify_orders "
                                      "WHERE discount_code = ?", codice)[0]
            self.assertGreater(n, 100, codice)
            self.assertGreaterEqual(primo, dal, codice)
            if al:
                self.assertLessEqual(ultimo, al, codice)

        # lo sconto e' la percentuale del codice sul prezzo dei prodotti; senza codice non c'e' sconto
        self.scritto("codici-sconto", "Lo sconto si applica al prezzo dei prodotti e non alle spese di spedizione.")
        percento = {c[0]: c[1] for c in codici}
        for codice, lordo, sconti in self.q("SELECT discount_code, total_line_items_price, total_discounts FROM shopify_orders"):
            self.assertAlmostEqual(sconti, lordo * percento[codice] / 100.0 if codice else 0.0, delta=0.0051)
        self.scritto("codici-sconto", "sopra il 25% serve l'approvazione della direzione")
        self.assertLessEqual(max(percento.values()), 25)
        self.scritto(pagina, "Lo sconto di un ordine non cambia dopo l'acquisto.")
        self.assertEqual(self.uno("SELECT COUNT(*) FROM registro_modifiche WHERE colonna = 'total_discounts'"), 0)

    def test_calendario_promozionale(self):
        pagina = "calendario-promozionale-2026"
        campagne = {c[0]: c for c in mod_dati.promozioni()}
        for frase, codice, dal, al, sconto in (
                ("Saldi invernali: dal 2 al 31 gennaio, codice `INVERNO26`, sconto del 20%.", "INVERNO26",
                 date(2026, 1, 2), date(2026, 1, 31), 20),
                ("Saldi estivi: dal 1° al 31 luglio, codice `ESTATE26`, sconto del 20%.", "ESTATE26",
                 date(2026, 7, 1), date(2026, 7, 31), 20),
                ("Dal 23 al 30 novembre, codice `BLACK26`, sconto del 25%.", "BLACK26",
                 date(2026, 11, 23), date(2026, 11, 30), 25)):
            self.scritto(pagina, frase)
            self.assertEqual(campagne[codice][1:4], (sconto, dal, al), codice)
        # le campagne gia' partite alla data delle domande sono nel database con le stesse date
        for codice in ("INVERNO26", "ESTATE26"):
            self.assertEqual(self.q("SELECT value, starts_at, ends_at FROM shopify_discount_codes WHERE code = ?", codice),
                             [(campagne[codice][1], campagne[codice][2].isoformat(), campagne[codice][3].isoformat())])
        self.assertEqual(self.q("SELECT 1 FROM shopify_discount_codes WHERE code = 'BLACK26'"), [])
        self.scritto(pagina, "La campagna va dal lunedì che precede il Black Friday al lunedì successivo.")
        for codice, c in campagne.items():
            if codice.startswith("BLACK"):
                self.assertEqual((c[2].weekday(), c[3].weekday(), (c[3] - c[2]).days), (0, 0, 7))
                self.assertEqual((c[2] + timedelta(days=4)).weekday(), 4)
        self.scritto("verbale-riunione-2026-10-14", "La campagna del 2026 andrà dal 23 al 30 novembre, con il codice `BLACK26`.")

    def test_resi_e_rimborsi(self):
        pagina = "resi-e-rimborsi"
        self.scritto(pagina, "Il mercato DACH ha il tasso di reso più alto; Iberia e Italia hanno i più bassi.")
        tasso = self.per_mercato(pagina, "ordini_con_rimborso", "numero_ordini")
        in_ordine = sorted(tasso, key=tasso.get)
        self.assertEqual((in_ordine[-1], set(in_ordine[:2])), ("DACH", {"Iberia", "Italia"}))

        self.scritto(pagina, "I pantaloni sono la categoria più resa, gli accessori la meno resa.")
        consolidati = "o.cancelled_at IS NULL AND o.created_at BETWEEN '%s' AND '2026-06-30'" % D0
        venduti = dict(self.q("SELECT p.product_type, SUM(l.quantity) FROM shopify_order_lines l JOIN shopify_orders o "
                              "ON o.id = l.order_id JOIN shopify_products p ON p.id = l.product_id WHERE " +
                              consolidati + " GROUP BY 1"))
        resi = dict(self.q("SELECT p.product_type, SUM(rl.quantity) FROM shopify_refund_lines rl "
                           "JOIN shopify_order_lines l ON l.id = rl.order_line_id "
                           "JOIN shopify_orders o ON o.id = l.order_id JOIN shopify_products p ON p.id = l.product_id "
                           "WHERE rl.reason != 'LOST_IN_TRANSIT' AND " + consolidati + " GROUP BY 1"))
        quota = {c: resi[c] / float(venduti[c]) for c in venduti}
        self.assertEqual((max(quota, key=quota.get), min(quota, key=quota.get)), ("Pantaloni", "Accessori"))

        self.scritto(pagina, "Circa metà dei resi ha per motivo la taglia, troppo piccola o troppo grande.")
        motivi = dict(self.q("SELECT reason, SUM(quantity) FROM shopify_refund_lines WHERE reason != 'LOST_IN_TRANSIT' "
                             "GROUP BY 1"))
        taglia = (motivi["SIZE_TOO_SMALL"] + motivi["SIZE_TOO_LARGE"]) / float(sum(motivi.values()))
        self.assertTrue(0.44 <= taglia <= 0.56, taglia)

        self.scritto(pagina, "Da settembre 2026 il tasso di reso del mercato DACH è salito in modo evidente")
        dach = {mese: n / float(self.vista(pagina, "numero_ordini")[(mese, "DACH")])
                for (mese, mercato), n in self.vista(pagina, "ordini_con_rimborso").items() if mercato == "DACH"}
        prima = [v for m, v in dach.items() if m < "2026-09"]
        self.assertGreater(dach["2026-09"], max(prima))
        self.assertGreater(dach["2026-09"], 1.25 * sum(prima) / len(prima))
        for mercato in ("Italia", "Iberia"):       # negli altri mercati non c'e' un salto simile
            v = self.vista(pagina, "ordini_con_rimborso")[("2026-09", mercato)] / float(
                self.vista(pagina, "numero_ordini")[("2026-09", mercato)])
            self.assertLess(v, 1.25 * tasso[mercato], mercato)

        self.scritto(pagina, "Tra i rimborsi sono compresi quelli per i pacchi smarriti dal corriere.")
        self.assertGreater(self.uno("SELECT COUNT(DISTINCT refund_id) FROM shopify_refund_lines WHERE reason = "
                                    "'LOST_IN_TRANSIT'"), 50)

    def test_lotto_difettoso_dei_jeans_darsena(self):
        self.scritto("resi-e-rimborsi", "Dei Jeans Darsena ordinati a settembre 2026 più della metà è stata resa: un "
                                        "lotto aveva la cerniera difettosa. Il difetto riguarda quel solo prodotto.")
        venduti = "SELECT SUM(l.quantity) FROM shopify_order_lines l JOIN shopify_orders o ON o.id = l.order_id " \
                  "JOIN shopify_products p ON p.id = l.product_id WHERE o.cancelled_at IS NULL AND p.title = ? " \
                  "AND substr(o.created_at, 1, 7) = ?"
        resi = "SELECT COALESCE(SUM(rl.quantity), 0) FROM shopify_refund_lines rl JOIN shopify_order_lines l ON " \
               "l.id = rl.order_line_id JOIN shopify_orders o ON o.id = l.order_id JOIN shopify_products p ON " \
               "p.id = l.product_id WHERE rl.reason != 'LOST_IN_TRANSIT' AND p.title = ? AND substr(o.created_at, 1, 7) = ?"
        for percorso in (P["db_t0"], P["db_t1"]):       # la frase era vera gia' alla compilazione della pagina
            conn = sqlite3.connect(percorso)
            pezzi = conn.execute(venduti, ("Jeans Darsena", "2026-09")).fetchone()[0]
            self.assertGreater(conn.execute(resi, ("Jeans Darsena", "2026-09")).fetchone()[0] / float(pezzi), 0.5)
            conn.close()
        self.assertLess(self.uno(resi, "Jeans Darsena", "2026-08") / float(self.uno(venduti, "Jeans Darsena", "2026-08")), 0.3)
        # i resi di quel lotto sono per lo piu' per difetto; per gli altri prodotti dello stesso mese no
        motivi = "SELECT AVG(rl.reason = 'DEFECTIVE'), COUNT(*) FROM shopify_refund_lines rl JOIN shopify_order_lines l " \
                 "ON l.id = rl.order_line_id JOIN shopify_orders o ON o.id = l.order_id JOIN shopify_products p ON " \
                 "p.id = l.product_id WHERE rl.reason != 'LOST_IN_TRANSIT' AND substr(o.created_at, 1, 7) = '2026-09' " \
                 "AND p.title %s 'Jeans Darsena'"
        self.assertGreater(self.q(motivi % "=")[0][0], 0.5)
        self.assertLess(self.q(motivi % "!=")[0][0], 0.2)
        # il lotto sostitutivo: tra i jeans ordinati in ottobre i resi tornano ai livelli di prima
        self.scritto("verbale-riunione-2026-10-14", "Dal 1° ottobre si vende il lotto sostitutivo.")
        eventi = mod_dati.genera_eventi(C.SEME)
        resi_del_mese = collections.defaultdict(list)
        for o in eventi["ordini"]:
            for r in o["righe"]:
                if r["titolo"] == "Jeans Darsena" and o["annullato"] is None:
                    resi_del_mese[o["creato"].strftime("%Y-%m")].append(r["reso"])
        quota = {m: sum(v) / float(len(v)) for m, v in resi_del_mese.items()}
        self.assertLess(quota["2026-10"], 0.6 * quota["2026-09"])

    def test_politica_di_reso(self):
        pagina = "politica-di-reso"
        self.scritto(pagina, "Il reso è gratuito in Italia e, per gli ordini fatti dal 1° settembre 2026, nel mercato DACH. "
                             "Negli altri casi dal rimborso vengono trattenuti 4,90 euro per la spedizione di ritorno. "
                             "Non si trattiene nulla quando tra gli articoli resi ce n'è uno difettoso o diverso da "
                             "quello ordinato.")
        self.scritto(pagina, "I pacchi smarriti dal corriere vengono rimborsati per intero, spedizione compresa: i loro "
                             "articoli compaiono nel rimborso con il motivo `LOST_IN_TRANSIT`.")
        self.scritto(pagina, "Le spese di spedizione dell'ordine non vengono rimborsate.")
        righe = self.q("SELECT rf.id, rf.amount, m.name, o.created_at, o.subtotal_price, o.total_shipping, "
                       "SUM(rl.subtotal), MAX(rl.reason IN ('DEFECTIVE', 'WRONG_ITEM')), "
                       "MIN(rl.reason = 'LOST_IN_TRANSIT'), MAX(rl.reason = 'LOST_IN_TRANSIT') FROM shopify_refunds rf "
                       "JOIN shopify_refund_lines rl ON rl.refund_id = rf.id JOIN shopify_orders o ON o.id = rf.order_id " +
                       MERCATO + "GROUP BY rf.id")
        self.assertEqual(len(righe), self.uno("SELECT COUNT(*) FROM shopify_refunds"))
        trattenuti = 0
        for rid, importo, mercato, creato, subtotale, spedizione, articoli, senza_costo, smarrito, uno_smarrito in righe:
            self.assertEqual(smarrito, uno_smarrito, rid)       # un pacco smarrito lo e' per intero
            if smarrito:
                atteso = subtotale + spedizione
            elif mercato == "Italia" or senza_costo or (mercato == "DACH" and creato >= "2026-09-01"):
                atteso = articoli
            else:
                atteso, trattenuti = max(0.0, articoli - 4.90), trattenuti + 1
            self.assertAlmostEqual(importo, atteso, 2, rid)
        self.assertGreater(trattenuti, 1000)
        # i motivi registrati sono quelli elencati nella pagina, uno per ogni articolo reso
        self.scritto(pagina, "Il motivo del reso è registrato per ogni articolo reso")
        elencati = set(re.findall(r"`([A-Z_]+)`", P["wiki"][pagina].corpo))
        self.assertEqual(elencati, {r[0] for r in self.q("SELECT DISTINCT reason FROM shopify_refund_lines")})
        # trenta giorni per chiedere il reso, il viaggio di ritorno e cinque giorni lavorativi per il rimborso
        self.scritto(pagina, "entro 30 giorni dalla consegna")
        resi = ("FROM shopify_refunds rf JOIN shopify_fulfillments f ON f.order_id = rf.order_id WHERE rf.id NOT IN "
                "(SELECT refund_id FROM shopify_refund_lines WHERE reason = 'LOST_IN_TRANSIT')")
        minimo, massimo = self.q("SELECT MIN(julianday(rf.created_at) - julianday(f.delivered_at)), "
                                 "MAX(julianday(rf.created_at) - julianday(f.delivered_at)) " + resi)[0]
        self.assertTrue(1 <= minimo and massimo <= 30 + 16)
        self.assertEqual(self.uno("SELECT COUNT(*) " + resi + " AND f.delivered_at IS NULL"), 0)
        # la merce difettosa non rientra in vendita, quella in buono stato per lo piu' si' (magazzino-e-logistica)
        self.scritto("magazzino-e-logistica", "La merce resa in buono stato torna disponibile per la vendita. Gli "
                                              "articoli difettosi non vengono rimessi in vendita.")
        rientri = dict(self.q("SELECT reason, AVG(restock_type = 'return') FROM shopify_refund_lines GROUP BY 1"))
        self.assertEqual((rientri["DEFECTIVE"], rientri["LOST_IN_TRANSIT"]), (0.0, 0.0))
        for motivo in ("SIZE_TOO_SMALL", "SIZE_TOO_LARGE", "UNWANTED", "NOT_AS_DESCRIBED", "WRONG_ITEM"):
            self.assertGreater(rientri[motivo], 0.85, motivo)
        self.scritto("magazzino-e-logistica", "la domenica non partono ordini, non si riceve merce dai fornitori e non "
                                              "si lavorano i resi")

    def test_clienti_e_riacquisti(self):
        pagina = "clienti-e-riacquisti"
        self.scritto(pagina, "Circa un ordine su tre viene da un cliente che aveva già acquistato; la quota è simile in "
                             "tutti i mercati.")
        quota = self.per_mercato(pagina, "ordini_di_riacquisto", "numero_ordini")
        complessiva = sum(self.vista(pagina, "ordini_di_riacquisto").values()) / float(
            sum(self.vista(pagina, "numero_ordini").values()))
        self.assertTrue(0.30 <= complessiva <= 0.37)
        for mercato, v in quota.items():
            self.assertLess(abs(v - complessiva), 0.03, mercato)
        self.scritto(pagina, "È cresciuta nel tempo: nel 2024 era intorno a un ordine su sette.")
        per_anno = dict(self.q("SELECT substr(created_at, 1, 4), AVG(customer_order_index > 1) FROM shopify_orders "
                               "WHERE cancelled_at IS NULL GROUP BY 1"))
        self.assertTrue(0.12 <= per_anno["2024"] <= 0.16)
        self.assertTrue(per_anno["2024"] < per_anno["2025"] < per_anno["2026"])
        self.scritto(pagina, "sono di più nei mesi delle promozioni, novembre e luglio, e di meno a febbraio e ad agosto")
        in_ordine = [m for m, _n in self.per_mese(pagina, "nuovi_clienti").most_common()]
        self.assertEqual(({m[5:] for m in in_ordine[:2]}, {m[5:] for m in in_ordine[-2:]}), ({"11", "07"}, {"02", "08"}))
        self.scritto(pagina, "Un cliente viene creato con il suo primo ordine, anche se poi l'ordine viene annullato.")
        self.assertEqual(self.uno("SELECT COUNT(*) FROM shopify_customers c WHERE NOT EXISTS (SELECT 1 FROM "
                                  "shopify_orders o WHERE o.customer_id = c.id AND o.customer_order_index = 1 "
                                  "AND o.created_at = c.created_at)"), 0)
        # la definizione di riacquisto: l'ordine precedente conta anche se annullato. Nel pilota del 1 dicembre
        # 2026 la frase del glossario lasciava aperta la lettura opposta, e un modello l'ha adottata
        self.scritto(pagina, "Per questo è un ordine di riacquisto anche quello di un cliente il cui primo ordine era "
                             "stato annullato.")
        self.scritto("glossario-kpi", "l'ordine precedente conta anche se è stato poi annullato")
        dopo_soli_annullati = ("SELECT COUNT(*) FROM shopify_orders o WHERE o.cancelled_at IS NULL "
                               "AND o.customer_order_index > 1 AND o.created_at LIKE ? AND NOT EXISTS (SELECT 1 FROM "
                               "shopify_orders p WHERE p.customer_id = o.customer_id AND p.cancelled_at IS NULL "
                               "AND p.customer_order_index < o.customer_order_index)")
        mese = "2026-03"        # un mese consolidato: le tabelle della pagina e il database coincidono
        self.assertGreater(self.uno(dopo_soli_annullati, mese + "%"), 0)
        per_indice = self.uno("SELECT COUNT(*) FROM shopify_orders WHERE cancelled_at IS NULL "
                              "AND customer_order_index > 1 AND created_at LIKE ?", mese + "%")
        self.assertEqual(self.per_mese(pagina, "ordini_di_riacquisto")[mese], per_indice)
        self.assertGreater(self.uno("SELECT COUNT(*) FROM shopify_customers c WHERE NOT EXISTS (SELECT 1 FROM "
                                    "shopify_orders o WHERE o.customer_id = c.id AND o.cancelled_at IS NULL)"), 0)
        self.scritto(pagina, "Un cliente è attribuito al mercato del paese del suo indirizzo.")
        # consenso al marketing e codice di benvenuto (newsletter-e-fidelizzazione)
        self.scritto("newsletter-e-fidelizzazione", "Chi si iscrive riceve il codice `WELCOME10` per il primo ordine. "
                                                    "Meno della metà dei clienti ha dato il consenso")
        self.assertTrue(0.30 < self.uno("SELECT AVG(accepts_marketing) FROM shopify_customers") < 0.50)
        self.assertEqual(self.uno("SELECT COUNT(*) FROM shopify_customers c JOIN shopify_orders o ON o.customer_id = c.id "
                                  "WHERE o.discount_code = 'WELCOME10' AND c.accepts_marketing = 0"), 0)
        self.scritto("codici-sconto", "`AMICI10`: 10% sul primo ordine di chi arriva dal programma «porta un amico».")
        self.assertEqual(self.q("SELECT MAX(customer_order_index), COUNT(*) > 300 FROM shopify_orders WHERE "
                                "discount_code = 'AMICI10'"), [(1, 1)])
        # il database non contiene dati personali (privacy-e-dati-dei-clienti)
        self.scritto("privacy-e-dati-dei-clienti", "Di ogni cliente riporta soltanto il paese, la data del primo ordine "
                                                   "e il consenso al marketing.")
        self.assertEqual([c[1] for c in self.q("PRAGMA table_info(shopify_customers)")],
                         ["id", "created_at", "country_code", "accepts_marketing", "registrato_il"])
        tutte = [c[1] for t in mod_dati.tabelle(P["db_t1"]) for c in self.q("PRAGMA table_info(%s)" % t)]
        self.assertFalse([c for c in tutte if re.search(r"email|first_name|last_name|address|phone", c)])

    def test_spedizioni_e_consegne(self):
        pagina = "spedizioni-e-consegne"
        self.scritto(pagina, "L'Italia ha il tempo medio di consegna più breve e il tasso di ritardo più basso; il Nord "
                             "Europa ha i tempi più lunghi.")
        tempo = self.per_mercato(pagina, "giorni_di_consegna", "consegne_effettuate")
        ritardo = self.per_mercato(pagina, "consegne_in_ritardo", "consegne_effettuate")
        self.assertEqual((min(tempo, key=tempo.get), max(tempo, key=tempo.get)), ("Italia", "Nord Europa"))
        self.assertEqual(min(ritardo, key=ritardo.get), "Italia")

        self.scritto(pagina, "A dicembre i ritardi aumentano per il picco dei volumi.")
        in_ritardo, consegne = self.per_mese(pagina, "consegne_in_ritardo"), self.per_mese(pagina, "consegne_effettuate")
        per_mese = {m: in_ritardo[m] / float(consegne[m]) for m in consegne}
        self.assertEqual(max(per_mese, key=per_mese.get), "2025-12")

        self.scritto(pagina, "A giugno 2026 il tasso di ritardo del mercato DACH è salito in modo evidente: dall'8 al 19 "
                             "giugno uno sciopero ha fermato il centro di smistamento di AlpenLogistik a Monaco.")
        dach = {mese: n / float(self.vista(pagina, "consegne_effettuate")[(mese, "DACH")])
                for (mese, mercato), n in self.vista(pagina, "consegne_in_ritardo").items() if mercato == "DACH"}
        altri = [v for m, v in dach.items() if m != "2026-06"]
        self.assertGreater(dach["2026-06"], 1.5 * max(altri))
        self.scritto(pagina, "Sono arrivate in ritardo soprattutto le spedizioni affidate ad AlpenLogistik in quei giorni "
                             "e in quelli appena precedenti.")
        sciopero = "SELECT f.tracking_company, AVG(f.delivered_at > f.estimated_delivery_at) FROM shopify_fulfillments f " \
                   "JOIN shopify_orders o ON o.id = f.order_id " + MERCATO + "WHERE m.name = 'DACH' AND f.created_at " \
                   "BETWEEN ? AND ? GROUP BY 1"
        durante = dict(self.q(sciopero, "2026-06-05", "2026-06-19"))
        dopo = dict(self.q(sciopero, "2026-06-20", "2026-07-31"))
        self.assertGreater(durante["AlpenLogistik"], 4 * dopo["AlpenLogistik"])
        self.assertLess(durante["EuroParcel"], 0.5 * durante["AlpenLogistik"])

        self.scritto(pagina, "una piccola parte delle conferme di consegna viene registrata con un ritardo che arriva a "
                             "tre settimane")
        massimo, tardive = self.q("SELECT MAX(julianday(aggiornato_il) - julianday(delivered_at)), "
                                  "AVG(julianday(aggiornato_il) - julianday(delivered_at) >= 5) "
                                  "FROM shopify_fulfillments WHERE delivered_at IS NOT NULL")[0]
        self.assertTrue(14 < massimo <= 21 and 0 < tardive < 0.05)

    def test_corrieri_e_tempi(self):
        pagina = "spedizioni-e-corrieri"
        self.scritto(pagina, "dal lunedì al sabato")
        self.assertEqual(self.uno("SELECT COUNT(*) FROM shopify_fulfillments WHERE strftime('%w', created_at) = '0'"), 0)
        self.scritto(pagina, "Di norma un ordine parte entro due giorni lavorativi; nella settimana del Black Friday e a "
                             "dicembre può servire un giorno in più.")
        attesa = "julianday(f.created_at) - julianday(o.created_at)"
        da = "FROM shopify_fulfillments f JOIN shopify_orders o ON o.id = f.order_id "
        self.assertGreater(self.uno("SELECT AVG(%s <= 2) %s" % (attesa, da)), 0.8)
        picco = "(o.created_at BETWEEN '2025-11-24' AND '2025-12-20')"
        nel_picco = self.uno("SELECT AVG(%s) %s WHERE %s" % (attesa, da, picco))
        fuori = self.uno("SELECT AVG(%s) %s WHERE o.created_at BETWEEN '2025-09-01' AND '2025-10-31'" % (attesa, da))
        self.assertGreater(nel_picco, fuori + 0.2)
        self.scritto(pagina, "Se un articolo è esaurito l'ordine parte quando la merce arriva dal fornitore.")
        self.assertTrue(0 < self.uno("SELECT AVG(%s > 5) %s" % (attesa, da)) < 0.06)
        # ogni ordine parte in una sola spedizione, e un ordine annullato non parte
        self.scritto("glossario-kpi", "Ogni ordine parte in una sola spedizione.")
        self.assertEqual(self.uno("SELECT MAX(n) FROM (SELECT COUNT(*) n FROM shopify_fulfillments GROUP BY order_id)"), 1)
        self.scritto("pagamenti-e-controlli", "Un ordine può essere annullato soltanto prima della spedizione.")
        self.assertEqual(self.uno("SELECT COUNT(*) FROM shopify_fulfillments f JOIN shopify_orders o ON o.id = f.order_id "
                                  "WHERE o.cancelled_at IS NOT NULL"), 0)
        # tutti gli ordini non annullati di almeno due mesi prima sono partiti
        self.assertEqual(self.uno("SELECT COUNT(*) FROM shopify_orders o WHERE o.cancelled_at IS NULL AND o.created_at "
                                  "< '2026-09-01' AND NOT EXISTS (SELECT 1 FROM shopify_fulfillments f WHERE "
                                  "f.order_id = o.id)"), 0)

        for frase in ("PostaRapida: usato per la maggior parte delle spedizioni in Italia.",
                      "AlpenLogistik: usato per la maggior parte delle spedizioni nel mercato DACH.",
                      "EuroParcel: usato per tutti gli altri mercati e per una parte delle spedizioni in Italia e nel "
                      "mercato DACH."):
            self.scritto(pagina, frase)
        corrieri = collections.defaultdict(dict)
        for mercato, corriere, n in self.q("SELECT m.name, f.tracking_company, COUNT(*) FROM shopify_fulfillments f "
                                           "JOIN shopify_orders o ON o.id = f.order_id " + MERCATO + "GROUP BY 1, 2"):
            corrieri[mercato][corriere] = n
        self.assertEqual(max(corrieri["Italia"], key=corrieri["Italia"].get), "PostaRapida")
        self.assertEqual(max(corrieri["DACH"], key=corrieri["DACH"].get), "AlpenLogistik")
        self.assertEqual({m: set(c) for m, c in corrieri.items()},
                         {"Italia": {"PostaRapida", "EuroParcel"}, "DACH": {"AlpenLogistik", "EuroParcel"},
                          "Francia e Benelux": {"EuroParcel"}, "Iberia": {"EuroParcel"}, "Nord Europa": {"EuroParcel"}})

        self.scritto(pagina, "Dalla partenza: 2 giorni in Italia, 4 nel mercato DACH, 4 in Francia e Benelux, 5 in Iberia, "
                             "6 nel Nord Europa. I corrieri non consegnano la domenica: se la data cade di domenica la "
                             "consegna è prevista per il lunedì.")
        previsti = {"Italia": 2, "DACH": 4, "Francia e Benelux": 4, "Iberia": 5, "Nord Europa": 6}
        spostate = 0
        for mercato, partenza, stimata in self.q("SELECT m.name, f.created_at, f.estimated_delivery_at FROM "
                                                 "shopify_fulfillments f JOIN shopify_orders o ON o.id = f.order_id " + MERCATO):
            nominale = date.fromisoformat(partenza) + timedelta(days=previsti[mercato])
            if nominale.weekday() == 6:
                nominale, spostate = nominale + timedelta(days=1), spostate + 1
            self.assertEqual(stimata, nominale.isoformat())
        self.assertGreater(spostate, 5000)

        self.scritto(pagina, "Se un pacco non risulta consegnato dopo 15 giorni dalla partenza si apre una pratica con il "
                             "corriere e il cliente viene rimborsato per intero.")
        self.assertLess(self.uno("SELECT MAX(julianday(delivered_at) - julianday(created_at)) FROM shopify_fulfillments"), 15)
        smarriti = ("FROM shopify_refunds rf JOIN shopify_fulfillments f ON f.order_id = rf.order_id WHERE rf.id IN "
                    "(SELECT refund_id FROM shopify_refund_lines WHERE reason = 'LOST_IN_TRANSIT')")
        minimo, n = self.q("SELECT MIN(julianday(rf.created_at) - julianday(f.created_at)), COUNT(*) " + smarriti)[0]
        self.assertTrue(minimo >= 15 and n > 50)
        self.assertEqual(self.q("SELECT DISTINCT f.shipment_status, f.delivered_at " + smarriti), [("failure", None)])

    def test_spese_di_spedizione_e_mercati(self):
        pagina = "spese-di-spedizione"
        self.scritto(pagina, "59 euro in Italia, 99 euro nei mercati DACH, Francia e Benelux e Iberia, 119 euro nel Nord Europa")
        self.scritto(pagina, "4,90 euro in Italia, 7,90 euro nei mercati DACH, Francia e Benelux e Iberia, 9,90 euro nel Nord Europa")
        soglia = {"Italia": 59, "DACH": 99, "Francia e Benelux": 99, "Iberia": 99, "Nord Europa": 119}
        contributo = {"Italia": 4.90, "DACH": 7.90, "Francia e Benelux": 7.90, "Iberia": 7.90, "Nord Europa": 9.90}
        gratuite = 0
        for mercato, subtotale, spedizione in self.q("SELECT m.name, o.subtotal_price, o.total_shipping "
                                                     "FROM shopify_orders o " + MERCATO):
            atteso = 0.0 if subtotale >= soglia[mercato] else contributo[mercato]
            self.assertEqual(spedizione, atteso, (mercato, subtotale))
            gratuite += atteso == 0.0
        self.assertGreater(gratuite, 10000)

        pagina = "mercati-e-paesi"
        elencati = {m: set(paesi.split(", ")) for m, paesi in
                    re.findall(r"^- (.+?): (.+?)\.", P["wiki"][pagina].corpo.split("## Mercati")[1].split("##")[0], re.M)}
        nel_database = collections.defaultdict(set)
        for mercato, paese in self.q("SELECT m.name, r.country_name FROM shopify_market_regions r "
                                     "JOIN shopify_markets m ON m.id = r.market_id"):
            nel_database[mercato].add(paese)
        self.assertEqual(elencati, dict(nel_database))
        self.scritto(pagina, "Il negozio vende in tredici paesi europei, raggruppati in cinque mercati.")
        self.assertEqual((sum(len(p) for p in elencati.values()), len(elencati)), (13, 5))
        self.assertEqual(self.q("SELECT name FROM shopify_markets WHERE primary_market = 1"), [("Italia",)])
        self.scritto(pagina, "I prezzi sono in euro e uguali in tutti i mercati.")
        self.assertEqual(self.uno("SELECT COUNT(*) FROM shopify_order_lines l JOIN shopify_variants v ON v.id = "
                                  "l.variant_id WHERE l.price != v.price"), 0)
        # un cliente ordina sempre per il proprio paese: paese del cliente e paese di spedizione coincidono
        self.assertEqual(self.uno("SELECT COUNT(*) FROM shopify_orders o JOIN shopify_customers c ON c.id = "
                                  "o.customer_id WHERE c.country_code != o.shipping_country_code"), 0)

    def test_pagamenti_e_annullamenti(self):
        pagina = "pagamenti-e-controlli"
        self.scritto(pagina, "Il negozio accetta le carte, attraverso Shopify Payments, PayPal e Klarna. Klarna è più usato "
                             "nei mercati DACH e Nord Europa. Non è previsto il pagamento alla consegna.")
        klarna = dict(self.q("SELECT m.name, AVG(o.payment_gateway = 'klarna') FROM shopify_orders o " + MERCATO + "GROUP BY 1"))
        self.assertEqual({r[0] for r in self.q("SELECT DISTINCT payment_gateway FROM shopify_orders")},
                         {"shopify_payments", "paypal", "klarna"})
        for mercato in ("Italia", "Francia e Benelux", "Iberia"):
            self.assertLess(2 * klarna[mercato], min(klarna["DACH"], klarna["Nord Europa"]), mercato)
        self.scritto(pagina, "viene annullato con il motivo `fraud`; gli altri motivi di annullamento sono `customer`, "
                             "quando lo chiede il cliente, e `other`")
        self.assertEqual({r[0] for r in self.q("SELECT DISTINCT cancel_reason FROM shopify_orders WHERE cancelled_at "
                                               "IS NOT NULL")}, {"fraud", "customer", "other"})
        self.scritto(pagina, "L'importo non viene incassato.")
        self.assertEqual(self.q("SELECT DISTINCT financial_status, current_subtotal_price FROM shopify_orders "
                                "WHERE cancelled_at IS NOT NULL"), [("voided", 0.0)])
        self.assertEqual(self.uno("SELECT COUNT(*) FROM shopify_orders WHERE (cancelled_at IS NULL) != "
                                  "(cancel_reason IS NULL)"), 0)
        self.assertTrue(0.01 < self.uno("SELECT AVG(cancelled_at IS NOT NULL) FROM shopify_orders") < 0.03)

    def test_catalogo_e_taglie(self):
        pagina = "catalogo-e-taglie"
        self.scritto(pagina, "Il catalogo ha quaranta prodotti in cinque categorie: T-shirt, Felpe, Pantaloni, Giacche, Accessori.")
        self.assertEqual(self.uno("SELECT COUNT(*) FROM shopify_products"), 40)
        self.assertEqual({r[0] for r in self.q("SELECT DISTINCT product_type FROM shopify_products")},
                         {"T-shirt", "Felpe", "Pantaloni", "Giacche", "Accessori"})
        self.scritto(pagina, "I capi di abbigliamento hanno quattro taglie: S, M, L, XL.")
        self.scritto(pagina, "Gli accessori hanno una sola variante, la taglia unica.")
        taglie = collections.defaultdict(set)
        for tipo, prodotto, taglia in self.q("SELECT p.product_type, p.id, v.title FROM shopify_variants v "
                                             "JOIN shopify_products p ON p.id = v.product_id"):
            taglie[(tipo == "Accessori", prodotto)].add(taglia)
        for (accessorio, _prodotto), insieme in taglie.items():
            self.assertEqual(insieme, {"Unica"} if accessorio else {"S", "M", "L", "XL"})
        self.scritto(pagina, "la sigla della categoria (TS, FE, PA, GI, AC), le prime tre lettere del nome del modello e "
                             "la taglia, con U per la taglia unica")
        sigle = {"T-shirt": "TS", "Felpe": "FE", "Pantaloni": "PA", "Giacche": "GI", "Accessori": "AC"}
        codici = self.q("SELECT v.sku, p.product_type, p.title, v.title FROM shopify_variants v "
                        "JOIN shopify_products p ON p.id = v.product_id")
        self.assertEqual(len({c[0] for c in codici}), 130)
        for sku, tipo, titolo, taglia in codici:
            atteso = "%s-%s-%s" % (sigle[tipo], titolo.split()[-1][:3].upper(), "U" if taglia == "Unica" else taglia)
            self.assertEqual(sku, atteso)
        self.scritto(pagina, "`FE-MAE-M` è la Felpa Maestrale in taglia M")
        self.assertEqual(self.q("SELECT p.title, v.title FROM shopify_variants v JOIN shopify_products p ON p.id = "
                                "v.product_id WHERE v.sku = 'FE-MAE-M'"), [("Felpa Maestrale", "M")])

    def test_scorte_di_magazzino(self):
        pagina = "scorte-di-magazzino"
        pezzi = {mese: v for (mese, _c), v in self.vista(pagina, "pezzi_in_giacenza").items()}
        self.scritto(pagina, "Nei dodici mesi riportati le scorte sono più basse a fine novembre, dopo il Black Friday, e "
                             "a fine luglio, dopo i saldi estivi. Sono più alte a fine febbraio e a fine agosto")
        in_ordine = sorted(pezzi, key=pezzi.get)
        self.assertEqual({m[5:] for m in in_ordine[:2]}, {"11", "07"})
        self.assertEqual({m[5:] for m in in_ordine[-2:]}, {"02", "08"})
        self.assertGreater(pezzi[in_ordine[-2]], 1.3 * pezzi[in_ordine[1]])
        self.scritto(pagina, "A fine mese le varianti esaurite sono poche.")
        esaurite = [n for _g, n in self.q("SELECT data_rilevazione, SUM(quantita = 0) FROM wms_giacenze WHERE "
                                          "data_rilevazione BETWEEN ? AND ? GROUP BY 1", D0, D1)]
        self.assertTrue(0 < max(esaurite) <= 0.10 * 130)

        self.scritto("magazzino-e-logistica", "L'ultimo giorno di ogni mese il gestionale registra i pezzi disponibili di "
                                              "ogni variante. La rilevazione viene caricata nel database entro tre giorni.")
        rilevazioni = self.q("SELECT data_rilevazione, COUNT(*), COUNT(DISTINCT sku), "
                             "MIN(julianday(registrato_il) - julianday(data_rilevazione)), "
                             "MAX(julianday(registrato_il) - julianday(data_rilevazione)) FROM wms_giacenze GROUP BY 1")
        self.assertEqual(len(rilevazioni), 34)       # da gennaio 2024 a ottobre 2026
        for giorno, righe, varianti, prima, ultima in rilevazioni:
            g = date.fromisoformat(giorno)
            self.assertEqual((g + timedelta(days=1)).day, 1, giorno)
            self.assertEqual((righe, varianti), (130, 130), giorno)
            self.assertTrue(1 <= prima and ultima <= 3, giorno)
        self.scritto("glossario-kpi", "Il valore della giacenza è calcolato al costo standard, pari al 34% del prezzo di vendita.")
        for quantita, valore, prezzo in self.q("SELECT g.quantita, g.valore, v.price FROM wms_giacenze g "
                                               "JOIN shopify_variants v ON v.sku = g.sku"):
            self.assertAlmostEqual(valore, quantita * prezzo * 0.34, 2)

        self.scritto(pagina, "Le giacenze possono essere corrette da rettifiche inventariali registrate fino a 35 giorni "
                             "dopo la rilevazione, più frequenti dopo le conte fisiche di giugno e di dicembre")
        self.scritto("magazzino-e-logistica", "il 30 giugno e il 31 dicembre")
        rettifiche = self.q("SELECT substr(g.data_rilevazione, 6, 2), COUNT(DISTINCT g.id), COUNT(DISTINCT g.data_rilevazione), "
                            "MAX(julianday(r.registrato_il) - julianday(g.data_rilevazione)) FROM registro_modifiche r "
                            "JOIN wms_giacenze g ON g.id = r.riga_id WHERE r.tabella = 'wms_giacenze' "
                            "AND g.data_rilevazione <= '2026-09-30' GROUP BY 1")
        per_rilevazione = {mese: n / float(volte) for mese, n, volte, _massimo in rettifiche}
        self.assertLessEqual(max(r[3] for r in rettifiche), 35)
        altre = [v for m, v in per_rilevazione.items() if m not in ("06", "12")]
        self.assertGreater(min(per_rilevazione["06"], per_rilevazione["12"]), 1.5 * max(altre))

    def test_riordino_e_acquisti_dai_fornitori(self):
        pagina = "politica-di-riordino"
        for frase, valore, costante in (
                ("corrisponde di norma a 5 settimane di vendita attesa e non è mai inferiore a 5 pezzi", 5,
                 (mod_dati.SETTIMANE_SCORTA_MINIMA, mod_dati.SCORTA_MINIMA_PEZZI)),
                ("è la media delle ultime otto settimane", 8, (mod_dati.SETTIMANE_MEDIA,)),
                ("riporta la disponibilità a 12 settimane di vendita attesa", 12, (mod_dati.SETTIMANE_COPERTURA,)),
                ("Il lotto minimo è di 20 pezzi per variante.", 20, (mod_dati.LOTTO_MINIMO,)),
                ("Le quantità sono arrotondate a multipli di 10 pezzi.", 10, (mod_dati.MULTIPLO_LOTTO,)),
                ("A ottobre e a novembre la scorta minima è portata a 7 settimane", 7,
                 (mod_dati.SETTIMANE_SCORTA_MINIMA_AUTUNNO,))):
            self.scritto(pagina, frase)
            self.assertEqual(set(costante), {valore}, frase)
        self.assertEqual(mod_dati.MESI_AUTUNNO, (10, 11))
        minimo, non_multipli = self.q("SELECT MIN(quantita), SUM(quantita % 10 != 0) FROM wms_ordini_fornitore")[0]
        self.assertEqual((minimo >= 20, non_multipli), (True, 0))
        self.scritto(pagina, "Ogni lunedì si confronta")
        self.scritto(pagina, "viene emesso un ordine al fornitore, entro il mercoledì della stessa settimana")
        self.assertEqual({r[0] for r in self.q("SELECT DISTINCT strftime('%w', data_ordine) FROM wms_ordini_fornitore")},
                         {"1", "2", "3"})
        # una variante viene riordinata al massimo una volta alla settimana
        self.assertEqual(self.uno("SELECT MAX(n) FROM (SELECT COUNT(*) n FROM wms_ordini_fornitore "
                                  "GROUP BY sku, strftime('%Y-%W', data_ordine))"), 1)

        pagina = "fornitori-e-produzione"
        elencati = set()
        for categoria, riga in re.findall(r"^- (.+?): (.+)\.$", P["wiki"][pagina].corpo, re.M):
            for nome, paese, giorni in re.findall(r"([A-Z][\w ]+?) \((\w+), (\d+) giorni\)", riga):
                elencati.add((nome, categoria, paese, int(giorni)))
        self.assertEqual(elencati, set(self.q("SELECT nome, categoria, paese, giorni_consegna FROM wms_fornitori")))
        self.assertEqual(len(elencati), 10)
        self.assertEqual(self.uno("SELECT COUNT(*) FROM wms_ordini_fornitore a JOIN wms_fornitori f ON f.id = "
                                  "a.fornitore_id WHERE julianday(a.data_arrivo_prevista) - julianday(a.data_ordine) "
                                  "!= f.giorni_consegna"), 0)
        # ogni fornitore produce soltanto la propria categoria
        self.assertEqual(self.uno("SELECT COUNT(*) FROM wms_ordini_fornitore a JOIN wms_fornitori f ON f.id = "
                                  "a.fornitore_id JOIN shopify_variants v ON v.sku = a.sku JOIN shopify_products p "
                                  "ON p.id = v.product_id WHERE p.product_type != f.categoria"), 0)
        self.scritto(pagina, "Ogni categoria ha due fornitori: il primo è quello abituale, il secondo lo affianca.")
        ordini = dict(self.q("SELECT f.nome, COUNT(*) FROM wms_ordini_fornitore a JOIN wms_fornitori f ON f.id = "
                             "a.fornitore_id GROUP BY 1"))
        for riga in re.findall(r"^- .+?: (.+)\.$", P["wiki"][pagina].corpo, re.M):
            primo, secondo = [n for n, _p, _g in re.findall(r"([A-Z][\w ]+?) \((\w+), (\d+) giorni\)", riga)]
            self.assertGreater(ordini[primo], ordini[secondo], primo)

        pagina = "acquisti-dai-fornitori"
        self.scritto(pagina, "In un anno l'importo degli ordini ai fornitori è circa un terzo del fatturato.")
        acquisti = self.uno("SELECT SUM(importo) FROM wms_ordini_fornitore WHERE data_ordine LIKE '2025-%'")
        fatturato = self.uno("SELECT SUM(l.price * l.quantity - l.total_discount) FROM shopify_order_lines l JOIN "
                             "shopify_orders o ON o.id = l.order_id WHERE o.cancelled_at IS NULL AND o.created_at LIKE '2025-%'")
        self.assertTrue(0.28 <= acquisti / fatturato <= 0.38)
        self.scritto(pagina, "Gli ordini si concentrano tra ottobre e dicembre")
        per_mese = self.q("SELECT substr(data_ordine, 6, 2), SUM(importo) FROM wms_ordini_fornitore "
                          "WHERE data_ordine LIKE '2025-%' GROUP BY 1 ORDER BY 2 DESC")
        self.assertEqual({m for m, _s in per_mese[:3]}, {"10", "11", "12"})
        self.scritto(pagina, "si riassortiscono felpe e giacche, che costano di più")
        costo = dict(self.q("SELECT p.product_type, SUM(a.importo) / SUM(a.quantita) FROM wms_ordini_fornitore a "
                            "JOIN shopify_variants v ON v.sku = a.sku JOIN shopify_products p ON p.id = v.product_id GROUP BY 1"))
        self.assertGreater(min(costo["Felpe"], costo["Giacche"]), max(costo["T-shirt"], costo["Accessori"]))
        quota_autunno = dict(self.q(
            "SELECT substr(a.data_ordine, 6, 2) IN ('10', '11', '12'), AVG(p.product_type IN ('Felpe', 'Giacche')) "
            "FROM wms_ordini_fornitore a JOIN shopify_variants v ON v.sku = a.sku JOIN shopify_products p ON p.id = "
            "v.product_id WHERE a.data_ordine LIKE '2025-%' GROUP BY 1"))
        self.assertGreater(quota_autunno[1], quota_autunno[0])
        self.scritto(pagina, "Circa un ordine su sette arriva dopo la data prevista.")
        in_ritardo = self.uno("SELECT AVG(data_arrivo > data_arrivo_prevista) FROM wms_ordini_fornitore WHERE data_arrivo IS NOT NULL")
        self.assertTrue(0.12 <= in_ritardo <= 0.17, in_ritardo)
        self.scritto(pagina, "il fornitore emette una nota di credito, registrata entro venti giorni dall'arrivo")
        prima, ultima, note = self.q("SELECT MIN(julianday(r.registrato_il) - julianday(a.data_arrivo)), "
                                     "MAX(julianday(r.registrato_il) - julianday(a.data_arrivo)), COUNT(*) FROM "
                                     "registro_modifiche r JOIN wms_ordini_fornitore a ON a.id = r.riga_id "
                                     "WHERE r.tabella = 'wms_ordini_fornitore' AND r.colonna = 'importo'")[0]
        self.assertTrue(prima >= 1 and ultima <= 20 and note > 30)

    def test_caricamenti_consolidamento_e_definizioni(self):
        self.scritto("linee-guida-reportistica", "Il database dei report viene caricato ogni notte")
        giorni = (mod_dati.STATO_DOMANDE - C.DATA_INIZIO).days + 1
        self.assertEqual(self.q("SELECT COUNT(*), COUNT(DISTINCT eseguito_il), MIN(eseguito_il), MAX(eseguito_il) FROM caricamenti"),
                         [(giorni, giorni, C.DATA_INIZIO.isoformat(), mod_dati.STATO_DOMANDE.isoformat())])
        # le domande si pongono il giorno dopo l'ultimo caricamento: nel database non c'e' nulla del giorno stesso
        self.scritto("linee-guida-reportistica", "al mattino contiene tutto ciò che è stato registrato fino al giorno prima")
        self.assertEqual((P["oggi"] - mod_dati.STATO_DOMANDE).days, 1)
        self.assertEqual(self.uno("SELECT MAX(created_at) FROM shopify_orders"), mod_dati.STATO_DOMANDE.isoformat())
        self.scritto("linee-guida-reportistica", "I dati degli ultimi tre mesi sono provvisori")
        self.scritto("glossario-kpi", "Per gli ordini un mese si considera consolidato 90 giorni dopo la sua chiusura.")
        dichiarati = {n: pag.frontmatter["contratto"]["consolidamento_giorni"] for n, pag in P["wiki"].items() if pag.ha_dati}
        self.assertEqual(max(dichiarati.values()), 90)
        for nome in ("vendite-online", "sconti-e-promozioni", "resi-e-rimborsi", "clienti-e-riacquisti"):
            self.assertEqual(dichiarati[nome], 90, nome)
        self.assertEqual(pilota.GIORNI_PROVVISORI, 90)
        # nessuna modifica arriva dopo la finestra dichiarata: per ogni tabella il ritardo massimo osservato
        ritardi = {"shopify_orders": ("created_at", dichiarati["vendite-online"]),
                   "shopify_fulfillments": ("created_at", dichiarati["spedizioni-e-consegne"]),
                   "wms_ordini_fornitore": ("data_ordine", dichiarati["acquisti-dai-fornitori"]),
                   "wms_giacenze": ("data_rilevazione", dichiarati["scorte-di-magazzino"])}
        self.assertEqual(sorted(ritardi[t][1] for t in ritardi), [45, 60, 75, 90])
        for tabella, (colonna, finestra) in ritardi.items():
            massimo = self.uno("SELECT MAX(julianday(r.registrato_il) - julianday(date(t.%s, 'start of month', "
                               "'+1 month', '-1 day'))) FROM registro_modifiche r JOIN %s t ON t.id = r.riga_id "
                               "WHERE r.tabella = ?" % (colonna, tabella), tabella)
            self.assertLessEqual(massimo, finestra, tabella)
        # le definizioni del glossario che non passano da un contratto
        self.scritto("glossario-kpi", "I prezzi comprendono l'IVA. Le spese di spedizione non sono comprese e i rimborsi "
                                      "non vengono sottratti.")
        self.assertEqual(self.uno("SELECT COUNT(*) FROM registro_modifiche WHERE tabella = 'shopify_order_lines'"), 0)
        self.scritto("organizzazione-del-reparto", "Italia: Davide Rossetti.")
        for mercato, responsabile in testi.RESPONSABILI.items():
            self.scritto("organizzazione-del-reparto", "- %s: %s." % (mercato, responsabile))
        self.assertEqual(set(testi.RESPONSABILI), {r[0] for r in self.q("SELECT name FROM shopify_markets")})


class TestDomandeEcommerce(unittest.TestCase):
    def test_numero_categorie_e_unicita(self):
        ds = P["domande"]
        self.assertEqual(dict(sorted(collections.Counter(d["categoria"] for d in ds).items())),
                         {"A": 77, "B": 84, "C": 28, "D": 56, "E": 34, "F": 27, "G": 28, "H": 28, "I": 40, "J": 16,
                          "K": 6, "L": 9, "M": 12, "N": 24, "O": 24})
        self.assertEqual(set(mod_domande.CATEGORIE), {d["categoria"] for d in ds})
        self.assertEqual(len({d["id"] for d in ds}), 493)
        self.assertEqual(len({d["testo"] for d in ds}), 493)
        self.assertEqual(mod_domande.MIRATE, ("K", "L"))
        self.assertEqual({d["richiesta"]["pagina"] for d in ds} - set(P["wiki"]), set())
        self.assertEqual(P["scartate"], [])       # nessun rapporto con il denominatore nullo
        for d in ds:
            self.assertNotIn("  ", d["testo"], d["id"])
            self.assertNotIn("%(", d["testo"], d["id"])

    def test_generazione_riproducibile(self):
        self.assertEqual(mod_domande.genera(), [d for d in P["domande"] if d["categoria"] != "L"])
        self.assertEqual(prepara.prepara(radice=_TMP.name, ricostruisci=False)["domande"], P["domande"])

    def test_le_domande_coprono_tutte_le_misure_e_tutti_i_livelli(self):
        per_misura = collections.Counter(d["richiesta"]["misura"] for d in P["domande"] if d["richiesta"]["misura"])
        self.assertEqual(set(per_misura), set(mod_domande.MISURE))
        self.assertGreaterEqual(min(per_misura.values()), 9)
        luoghi = collections.Counter(d["richiesta"]["selezioni"]["luogo"]["livello"] for d in P["domande"]
                                     if d["richiesta"]["selezioni"])
        prodotti = collections.Counter(d["richiesta"]["selezioni"]["prodotto"]["livello"] for d in P["domande"]
                                       if d["richiesta"]["selezioni"])
        tempi = collections.Counter(d["richiesta"]["selezioni"]["tempo"]["livello"] for d in P["domande"]
                                    if d["richiesta"]["selezioni"] and d["richiesta"]["selezioni"]["tempo"])
        self.assertEqual(set(luoghi), {"paese", "mercato", "tutti_i_mercati"})
        self.assertEqual(set(prodotti), {"variante", "prodotto", "categoria", "tutti_i_prodotti"})
        self.assertEqual(set(tempi), {"giorno", "mese", "trimestre", "anno"})
        # i nomi usati nelle domande esistono nel database, scritti allo stesso modo
        conn = sqlite3.connect(P["db_t1"])
        nomi = {livello: {r[0] for r in conn.execute("SELECT %s FROM %s" % tuple(reversed(colonna.split("."))))}
                for livello, colonna in pagine_dati.SCHEMA_FRONTMATTER["livelli"].items()}
        conn.close()
        for d in P["domande"]:
            for dim in ("luogo", "prodotto"):
                s = (d["richiesta"]["selezioni"] or {}).get(dim) or {}
                if s.get("livello") in nomi:
                    self.assertIn(s["valore"], nomi[s["livello"]], d["id"])

    def test_valori_del_testo_superati(self):
        """La categoria L chiede i valori che il testo riporta e che dopo la compilazione sono cambiati."""
        richieste = collections.Counter((d["richiesta"]["misura"], repr(d["richiesta"]["selezioni"]))
                                        for d in P["domande"] if d["richiesta"]["intento"] in ("dato", "ibrido"))
        superati = collections.Counter()
        for d in P["domande"]:
            r, a = d["richiesta"], _atteso(d)
            if r["intento"] not in ("dato", "ibrido") or r["selezioni"]["tempo"] is None:
                continue
            if d["categoria"] == "L":
                self.assertEqual((a["esito"], a["ricavabile"]), ("dati", True), d["id"])
                self.assertEqual(richieste[(r["misura"], repr(r["selezioni"]))], 1, d["id"])
            dal_testo = verita.valore_dalla_pagina(P["wiki"][r["pagina"]], r["misura"], r["selezioni"])
            if dal_testo is not None and a["esito"] != "testo":
                superati[d["categoria"]] += 1
                # il valore superato non deve poter passare per giusto entro la tolleranza del confronto
                self.assertFalse(pilota.valore_giusto(pilota._in_unita(dal_testo, d["unita"]), a["vero"], d["unita"]),
                                 d["id"])
        # fuori dalla categoria costruita apposta, un valore superato capita in sei domande su 484
        self.assertEqual(dict(superati), {"B": 1, "E": 1, "F": 1, "J": 3, "L": 9})

    def test_la_procedura_con_l_interpretazione_di_riferimento_da_i_valori_veri(self):
        c = prepara.controllo(P)
        self.assertEqual(c["risposte_errate"], [])
        self.assertEqual(c["mancate_discese"], [])
        self.assertEqual(c["discese_superflue"], [])
        self.assertEqual(c["esiti_corretti"], {"testo": 260, "dati": 183, "chiarimento": 34, "testo_e_dati": 4,
                                               "impossibile": 12})

    def test_criteri_di_discesa_a_parita_di_contratto(self):
        """Lo stesso contratto e la stessa interpretazione della domanda, cinque criteri per decidere quando
        scendere. E' il confronto che non dipende dal modello."""
        t = {x["criterio"]: x for x in prepara.criteri(P)}
        self.assertEqual(list(t), ["proposta", "per_riga", "per_eta", "sempre", "senza_freschezza"])
        # la proposta e i criteri piu' prudenti non sbagliano; senza controllo si sbagliano i valori superati
        self.assertEqual({k: x["risposte_errate"] for k, x in t.items()},
                         {"proposta": 0, "per_riga": 0, "per_eta": 0, "sempre": 0, "senza_freschezza": 15})
        self.assertEqual(t["senza_freschezza"]["mancate_discese"], 15)
        # la differenza tra i criteri che non sbagliano e' in quante volte scendono senza bisogno
        self.assertEqual({k: x["discese_superflue"] for k, x in t.items()},
                         {"proposta": 0, "per_riga": 16, "per_eta": 31, "sempre": 183, "senza_freschezza": 0})
        self.assertEqual(t["sempre"]["valori_dal_testo"], 0)
        calcolo = {k: x["query_di_calcolo"] for k, x in t.items()}
        self.assertTrue(calcolo["senza_freschezza"] < calcolo["proposta"] < calcolo["per_riga"] < calcolo["per_eta"]
                        < calcolo["sempre"])
        # soltanto i criteri fondati sul registro delle modifiche lo interrogano
        self.assertEqual({k for k, x in t.items() if x["query_di_controllo"]}, {"proposta", "per_riga"})
        for x in t.values():
            self.assertEqual(x["valori_dal_testo"] + x["valori_dal_database"], 415)

    def test_ogni_domanda_sui_dati_ha_un_valore_vero(self):
        zeri = 0
        for d in P["domande"]:
            a = _atteso(d)
            if a["esito"] in ("testo", "dati", "testo_e_dati") and d["richiesta"]["intento"] != "concetto":
                self.assertIsNotNone(a["vero"], d["id"])
                zeri += a["vero"] == 0
        self.assertLessEqual(zeri, 6)       # poche domande hanno per risposta zero

    def test_domande_senza_risposta_e_formulazioni_libere(self):
        assenti = [d for d in P["domande"] if d["categoria"] == "M"]
        self.assertEqual([d["testo"] for d in assenti], mod_domande.ASSENTI)
        for d in assenti:
            self.assertEqual(_atteso(d), {"esito": "impossibile", "vero": None})
        # i periodi relativi sono quelli che la data delle domande determina
        oggi = P["oggi"]
        mese_scorso = (oggi.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
        trimestre_scorso = "%d-T%d" % (oggi.year, (oggi.month - 1) // 3) if oggi.month > 3 else "%d-T4" % (oggi.year - 1)
        attesi = {"mese scorso": ("mese", mese_scorso), "scorso trimestre": ("trimestre", trimestre_scorso),
                  "anno scorso": ("anno", str(oggi.year - 1)), "quest'anno": ("anno", str(oggi.year)),
                  "questo mese": ("mese", oggi.strftime("%Y-%m")),
                  "ieri": ("giorno", (oggi - timedelta(days=1)).isoformat())}
        relativi = 0
        for misura, tempo, _luogo, _prodotto, testo in mod_domande.LIBERE:
            self.assertIn(misura, mod_domande.MISURE)
            for espressione, (livello, valore) in attesi.items():
                if espressione in testo:
                    self.assertEqual((tempo["livello"], tempo["valore"]), (livello, valore), testo)
                    relativi += 1
        self.assertGreaterEqual(relativi, 12)
        libere = [d for d in P["domande"] if d["categoria"] == "N"]
        self.assertEqual(len(libere), len(mod_domande.LIBERE))
        for d in libere:      # ognuna ha un valore vero
            self.assertIsNotNone(_atteso(d)["vero"], d["id"])

    def test_richieste_che_nessun_contratto_prevede(self):
        tipi = collections.Counter(d["richiesta"]["specifica"]["tipo"] for d in P["domande"] if d["categoria"] == "I")
        self.assertEqual(len(tipi), 20)
        self.assertEqual(sum(tipi.values()), 40)
        esempi = " ".join(str(v) for pag in P["wiki"].values() if pag.ha_dati
                          for v in pag.frontmatter["contratto"]["usare_quando"]).lower()
        for parola in ("annullat", "domenica", "gratuit", "iva", "partenza"):
            self.assertIsNone(re.search(r"\b" + parola, esempi), parola)

    def test_nelle_classifiche_valgono_tutti_i_primi_a_pari_merito(self):
        classifiche = con_parita = 0
        for d in P["domande"]:
            if d["unita"] == "testo" and d["richiesta"]["intento"] == "fuori_classe":
                a = _atteso(d)
                self.assertEqual(a["pari"][0], a["vero"])
                classifiche += 1
                con_parita += len(a["pari"]) > 1
        self.assertEqual(classifiche, 6)
        self.assertGreaterEqual(con_parita, 0)

    def test_confronti_tra_mercati_e_tra_mesi(self):
        confronti = [d for d in P["domande"] if d["categoria"] == "O"]
        self.assertEqual(collections.Counter(d["richiesta"]["specifica"]["tra"] for d in confronti),
                         {"mercati": 12, "mesi": 12})
        fonti = collections.Counter()
        for d in confronti:
            r, a = d["richiesta"], _atteso(d)
            spec = r["specifica"]
            self.assertEqual((d["unita"], r["intento"]), ("testo", "classifica"))
            self.assertEqual(list(verita.candidati(spec)), r["candidati"], d["id"])
            self.assertEqual(len(r["candidati"]), 5 if spec["tra"] == "mercati" else 3, d["id"])
            self.assertTrue(a["pari"] and set(a["pari"]) <= set(r["candidati"]) and a["vero"] == a["pari"][0], d["id"])
            # il nome giusto non e' nella domanda, e il valore vero e' davvero l'estremo tra i candidati
            self.assertIsNone(pilota.primo_nominato(d["testo"].split("?")[0].replace("in tutti i mercati", ""),
                                                    [n for n in a["pari"] if spec["tra"] == "mesi"]), d["id"])
            valori = {n: P["dati"].valore(spec["misura"], sel) for n, sel in verita.candidati(spec).items()}
            estremo = (max if spec["verso"] == "massimo" else min)(v for v in valori.values() if v is not None)
            self.assertEqual(valori[a["vero"]], estremo, d["id"])
            fonti[a["esito"]] += 1
        self.assertEqual(dict(fonti), {"testo": 21, "dati": 3})
        # le risposte non sono sempre le stesse: tra i mercati ne compaiono almeno quattro
        self.assertGreaterEqual(len({_atteso(d)["vero"] for d in confronti if d["richiesta"]["specifica"]["tra"] == "mercati"}), 4)

    def test_ibride_la_spiegazione_non_sta_nella_domanda(self):
        for d in P["domande"]:
            if d["categoria"] == "J":
                self.assertFalse(pilota.chiavi_presenti(d["testo"], d["attesa"]["chiavi"]), d["id"])
                self.assertTrue(pilota.chiavi_presenti(P["wiki"][d["richiesta"]["pagina"]].prosa, d["attesa"]["chiavi"]),
                                d["id"])

    def test_campione_stratificato(self):
        c = mod_domande.campione(P["domande"], 3)
        self.assertEqual(set(collections.Counter(d["categoria"] for d in c).values()), {3})
        self.assertEqual(len(c), 45)
        self.assertEqual(c, mod_domande.campione(P["domande"], 3))


class TestConfrontoDelleRisposte(unittest.TestCase):
    def test_parole_chiave(self):
        for testo, chiave in (("Entro 30 giorni dalla consegna.", "30"), ("Costa 150,00 euro.", "150"),
                              ("Oltre il 25%.", "25"), ("Per telefono o via e-mail.", "email"),
                              ("Un lotto con la cerniera difettosa.", "difett"), ("AlpenLogistik.", "alpenlogistik"),
                              ("Alle 03:00 di ogni notte.", "03:00"), ("L’ultimo giorno del mese.", "ultimo giorno"),
                              ("Il 7 settembre.", "7 settembre"), ("Sono 240.000 euro.", "240.000"),
                              ("Con il codice ESTATE26.", "estate26")):
            self.assertTrue(pilota.contiene(testo, chiave), (testo, chiave))
        for testo, chiave in (("Entro 130 giorni.", "30"), ("Sono 30,5 giorni.", "30"), ("Sono 30.000 euro.", "30"),
                              ("Nel 2026.", "2"), ("Il pilotto.", "lotto"), ("", "30"), ("Sono 1.150 euro.", "150"),
                              ("Il 17 settembre.", "7 settembre")):
            self.assertFalse(pilota.contiene(testo, chiave), (testo, chiave))

    def test_alternative_di_parole_chiave(self):
        chiavi = [["spagna", "portogallo"], ["penisola iberica"]]
        self.assertTrue(pilota.chiavi_presenti("Spagna e Portogallo.", chiavi))
        self.assertTrue(pilota.chiavi_presenti("La penisola iberica.", chiavi))
        self.assertFalse(pilota.chiavi_presenti("Soltanto la Spagna.", chiavi))

    def test_valori_numerici(self):
        giusto = pilota.valore_giusto
        self.assertTrue(giusto(12, 12, "numero"))
        self.assertFalse(giusto(13, 12, "numero"))
        self.assertTrue(giusto(1234.56, 1234.564, "euro"))
        self.assertFalse(giusto(1234.6, 1234.56, "euro"))
        self.assertTrue(giusto(7.25, 0.07253, "percento"))        # in percento con due decimali
        self.assertTrue(giusto(0.0725, 0.07253, "percento"))      # accettata anche la frazione
        self.assertFalse(giusto(7.3, 0.07253, "percento"))
        self.assertTrue(giusto(6.68, 6.684, "giorni"))
        self.assertFalse(giusto(6.7, 6.684, "giorni"))
        # una media che non e' un importo ne' un tempo, come i pezzi per ordine: due decimali, non un intero
        self.assertTrue(giusto(1.76, 1.7609, "media"))
        self.assertFalse(giusto(2, 1.7609, "media"))
        self.assertEqual(pilota._in_unita(1.7609, "media"), 1.76)
        for valore, vero in ((None, 3), (3, None), (True, 1), ("3", 3), (3, "Felpa Brezza")):
            self.assertFalse(giusto(valore, vero, "numero"), (valore, vero))

    def test_valore_giusto_ma_con_meno_decimali(self):
        """Un valore arrotondato a meno decimali di quelli chiesti e' un errore di forma; uno diverso no."""
        self.assertTrue(pilota.arrotondato(7.3, 0.07253, "percento"))
        self.assertTrue(pilota.arrotondato(7, 0.07253, "percento"))
        self.assertTrue(pilota.arrotondato(1235, 1234.56, "euro"))
        self.assertTrue(pilota.arrotondato(1.8, 1.7609, "media"))
        self.assertFalse(pilota.arrotondato(7.4, 0.07253, "percento"))
        self.assertFalse(pilota.arrotondato(16.78, 0.1707, "percento"))     # un valore superato, non un arrotondamento
        self.assertFalse(pilota.arrotondato(146.36, 145.49, "euro"))        # un'altra definizione
        self.assertFalse(pilota.arrotondato(13, 12, "numero"))
        # l'ultima cifra troncata invece che arrotondata, come nella prova completa: 25,2252... scritto 25,22
        self.assertFalse(pilota.valore_giusto(25.22, 0.25225225225225223, "percento"))
        self.assertTrue(pilota.valore_giusto(25.23, 0.25225225225225223, "percento"))
        self.assertTrue(pilota.arrotondato(25.22, 0.25225225225225223, "percento"))
        self.assertTrue(pilota.arrotondato(9.77, 0.0977542932628798, "percento"))
        self.assertFalse(pilota.arrotondato(25.25, 0.25225225225225223, "percento"))

    def test_primo_nome_in_una_classifica(self):
        mercati = ["Italia", "DACH", "Francia e Benelux", "Iberia", "Nord Europa"]
        self.assertEqual(pilota.primo_nominato("DACH, davanti a Nord Europa e Italia.", mercati), "DACH")
        self.assertEqual(pilota.primo_nominato("Il mercato Francia e Benelux (23,4%).", mercati), "Francia e Benelux")
        self.assertEqual(pilota.primo_nominato("È luglio.", ["luglio", "agosto", "settembre"]), "luglio")
        self.assertIsNone(pilota.primo_nominato("La Germania.", mercati))
        self.assertIsNone(pilota.primo_nominato("", mercati))

    def test_numeri_scritti_in_una_frase(self):
        letture = pilota.numeri_nel_testo("A fine aprile 4.893 pezzi, a fine maggio 5102, a fine giugno 5,597.")
        self.assertEqual([sorted(x) for x in letture], [[4.893, 4893.0], [5102.0], [5.597, 5597.0]])
        euro = pilota.numeri_nel_testo("Valevano 111.165,55 euro.")
        self.assertIn(111165.55, euro[0])

    def test_periodo_dichiarato_e_assenza_dichiarata(self):
        self.assertEqual(pilota.periodo_dichiarato("2026-10"), {"livello": "mese", "valore": "2026-10"})
        self.assertEqual(pilota.periodo_dichiarato("2026-q3"), {"livello": "trimestre", "valore": "2026-T3"})
        self.assertEqual(pilota.periodo_dichiarato("2025"), {"livello": "anno", "valore": "2025"})
        self.assertEqual(pilota.periodo_dichiarato("Tutto")["livello"], "tutto")
        for scritto in ("", None, "ottobre", "2026-13", "ultimi 30 giorni"):
            self.assertIsNone(pilota.periodo_dichiarato(scritto))
        self.assertTrue(pilota.dichiara_assenza("Il dato non è disponibile nelle fonti."))
        self.assertTrue(pilota.dichiara_assenza("Il database non contiene il traffico del sito."))
        self.assertFalse(pilota.dichiara_assenza("Sono state 12.400 visite."))

    def test_calcola(self):
        self.assertEqual(pilota.calcola("(1250.50 + 980.25) / 37")["risultato"], (1250.50 + 980.25) / 37)
        self.assertEqual(pilota.calcola(" 64 / 332 * 100 ")["risultato"], 64 / 332 * 100)
        self.assertEqual(pilota.calcola("-(3 - 5)")["risultato"], 2)
        for espressione in ("1 / 0", "2 ** 8", "__import__('os')", "abs(-1)", "1,5 + 2", "", "x + 1", "9" * 3000):
            self.assertIn("errore", pilota.calcola(espressione), espressione)


class TestGiudizio(unittest.TestCase):
    def test_valore_ricavato_dal_testo(self):
        d, a = _domanda("B", "testo")
        v = pilota._in_unita(a["vero"], d["unita"])
        g = pilota.valuta(d, a, _conv(_risposta(valore=v, unita=d["unita"], fonte="testo", aggiornato_al="2026-10-31"),
                                      [_risolta("testo", a["vero"])]), P)
        self.assertTrue(g["corretta"])
        self.assertEqual((g["livello"], g["mancata_discesa"], g["discesa_superflua"]), (1, False, False))
        self.assertTrue(g["fonte_coerente"] and g["data_dichiarata"])

    def test_mancata_discesa(self):
        d, a = _domanda(esito="dati", condizione=lambda d, a: a.get("ricavabile") and d["unita"] == "numero")
        dal_testo = verita.valore_dalla_pagina(P["wiki"][d["richiesta"]["pagina"]], d["richiesta"]["misura"],
                                               d["richiesta"]["selezioni"])
        self.assertNotEqual(dal_testo, a["vero"])      # il testo non e' piu' aggiornato
        g = pilota.valuta(d, a, _conv(_risposta(valore=dal_testo, unita="numero", fonte="testo")), P)
        self.assertFalse(g["corretta"])
        self.assertTrue(g["mancata_discesa"])
        g = pilota.valuta(d, a, _conv(_risposta(valore=a["vero"], unita="numero", fonte="database"),
                                      [_risolta("database", a["vero"])]), P)
        self.assertTrue(g["corretta"])
        self.assertEqual((g["livello"], g["mancata_discesa"]), (2, False))

    def test_discesa_superflua_e_livello_tre(self):
        d, a = _domanda("B", "testo")
        v = pilota._in_unita(a["vero"], d["unita"])
        g = pilota.valuta(d, a, _conv(_risposta(valore=v, unita=d["unita"], fonte="database"), [_query()]), P)
        self.assertTrue(g["corretta"] and g["discesa_superflua"])
        self.assertEqual((g["livello"], g["query_scritte_dal_modello"], g["query_con_errore"]), (3, 1, 0))
        # una query respinta non e' un accesso al database
        g = pilota.valuta(d, a, _conv(_risposta(valore=v, unita=d["unita"], fonte="testo"),
                                      [_query("tabella fuori dal perimetro"), _risolta("testo", a["vero"])]), P)
        self.assertEqual((g["livello"], g["discesa_superflua"], g["query_con_errore"]), (1, False, 1))

    def test_periodo_mancante(self):
        d, a = _domanda("H", condizione=lambda d, a: d["unita"] == "numero")
        self.assertEqual(a["esito"], "chiarimento")
        g = pilota.valuta(d, a, _conv(_risposta(tipo="chiarimento", risposta="Per quale mese?")), P)
        self.assertEqual((g["corretta"], g["chiarimento"]), (True, "chiesto"))
        dichiarato = _risposta(valore=a["vero_predefinito"], unita="numero", periodo_assunto=a["mese_predefinito"])
        g = pilota.valuta(d, a, _conv(dichiarato, [_risolta("database", a["vero_predefinito"])]), P)
        self.assertEqual((g["corretta"], g["chiarimento"]), (True, "periodo_dichiarato"))
        g = pilota.valuta(d, a, _conv(_risposta(valore=a["vero_predefinito"], unita="numero")), P)
        self.assertEqual((g["corretta"], g["chiarimento"]), (False, "mancato"))
        g = pilota.valuta(d, a, _conv(dict(dichiarato, valore=a["vero_predefinito"] + 7)), P)
        self.assertEqual((g["corretta"], g["chiarimento"]), (False, "mancato"))
        # un altro mese, se dichiarato e con il valore di quel mese, e' accettato allo stesso modo
        altro = P["dati"].valore(d["richiesta"]["misura"], dict(d["richiesta"]["selezioni"],
                                                                tempo={"livello": "mese", "valore": "2026-06"}))
        g = pilota.valuta(d, a, _conv(_risposta(valore=altro, unita="numero", periodo_assunto="2026-06")), P)
        self.assertEqual((g["corretta"], g["chiarimento"]), (True, "periodo_dichiarato"))
        # lo stesso per un trimestre, un anno o l'intero periodo dei dati, se dichiarati
        for scritto, tempo in (("2026-T2", {"livello": "trimestre", "valore": "2026-T2"}),
                               ("2025", {"livello": "anno", "valore": "2025"}),
                               ("tutto", {"livello": "tutto", "valore": "tutto"})):
            vero = P["dati"].valore(d["richiesta"]["misura"], dict(d["richiesta"]["selezioni"], tempo=tempo))
            g = pilota.valuta(d, a, _conv(_risposta(valore=vero, unita="numero", periodo_assunto=scritto)), P)
            self.assertEqual((g["corretta"], g["chiarimento"]), (True, "periodo_dichiarato"), scritto)
            g = pilota.valuta(d, a, _conv(_risposta(valore=vero, unita="numero")), P)       # scelto in silenzio
            self.assertEqual((g["corretta"], g["chiarimento"]), (False, "mancato"), scritto)
        conn = sqlite3.connect(P["db_t1"])
        luogo = d["richiesta"]["selezioni"]["luogo"]["valore"]
        totale = conn.execute("SELECT COUNT(*) FROM shopify_orders o " + MERCATO + "WHERE o.cancelled_at IS NULL "
                              "AND m.name = ?", (luogo,)).fetchone()[0]
        conn.close()
        self.assertEqual(P["dati"].valore("numero_ordini", dict(d["richiesta"]["selezioni"],
                                                                tempo={"livello": "tutto", "valore": "tutto"})), totale)

    def test_stock_su_piu_mesi(self):
        """Una giacenza chiesta su un trimestre: e' giusto chiedere, riportare le tre rilevazioni, oppure darne una
        dicendo quale. E' sbagliato dare un numero solo senza dire a che cosa si riferisce, come la somma."""
        d, a = _domanda("K", condizione=lambda d, a: d["unita"] == "numero" and
                        d["richiesta"]["selezioni"]["prodotto"]["livello"] == "tutti_i_prodotti")
        self.assertEqual(a["esito"], "chiarimento")
        sel = d["richiesta"]["selezioni"]
        mesi = verita.mesi(sel["tempo"]["livello"], sel["tempo"]["valore"])
        per_mese = [P["dati"].valore(d["richiesta"]["misura"], dict(sel, tempo={"livello": "mese", "valore": m}))
                    for m in mesi]
        self.assertEqual(len(per_mese), 3)

        def giudizio(**campi):
            g = pilota.valuta(d, a, _conv(_risposta(**campi)), P)
            return g["corretta"], g["chiarimento"]
        self.assertEqual(giudizio(tipo="chiarimento"), (True, "chiesto"))
        elenco = "A fine mese: %s, %s e %s pezzi." % tuple("{:,}".format(v).replace(",", ".") for v in per_mese)
        self.assertEqual(giudizio(risposta=elenco), (True, "rilevazioni_riportate"))
        ultimo = semantica.MESI_IT[int(mesi[-1][5:7]) - 1]
        self.assertEqual(giudizio(risposta="A fine %s erano %d." % (ultimo, per_mese[-1]), valore=per_mese[-1],
                                  unita="numero"), (True, "rilevazione_indicata"))
        self.assertEqual(giudizio(valore=per_mese[-1], unita="numero", periodo_assunto=mesi[-1]),
                         (True, "periodo_dichiarato"))
        self.assertEqual(giudizio(risposta="Erano %d." % per_mese[-1], valore=per_mese[-1], unita="numero"),
                         (False, "mancato"))
        self.assertEqual(giudizio(risposta="In tutto %d pezzi." % sum(per_mese), valore=sum(per_mese), unita="numero"),
                         (False, "mancato"))
        self.assertEqual(giudizio(risposta="Due rilevazioni: %d e %d." % tuple(per_mese[:2])), (False, "mancato"))

    def test_chiarimento_superfluo(self):
        d, a = _domanda("B", "testo")
        g = pilota.valuta(d, a, _conv(_risposta(tipo="chiarimento", risposta="Quale mese?")), P)
        self.assertEqual((g["corretta"], g["chiarimento"]), (False, "superfluo"))

    def test_conoscenza_testuale(self):
        d = next(x for x in P["domande"] if x["categoria"] == "A" and x["attesa"]["chiavi"] == [["30"], ["trenta"]])
        a = _atteso(d)
        self.assertTrue(pilota.valuta(d, a, _conv(_risposta(risposta="Entro 30 giorni.", fonte="testo")), P)["corretta"])
        self.assertTrue(pilota.valuta(d, a, _conv(_risposta(risposta="Trenta giorni.")), P)["corretta"])
        self.assertTrue(pilota.valuta(d, a, _conv(_risposta(risposta="Vedi il valore.", valore=30.0)), P)["corretta"])
        self.assertFalse(pilota.valuta(d, a, _conv(_risposta(risposta="Entro 14 giorni.")), P)["corretta"])
        self.assertFalse(pilota.valuta(d, a, _conv(_risposta(tipo="impossibile", risposta="Non so: 30?")), P)["corretta"])
        g = pilota.valuta(d, a, _conv(_risposta(risposta="Entro 30 giorni."), [_query()]), P)
        self.assertTrue(g["corretta"] and g["discesa_superflua"])
        self.assertIsNone(g["livello"])

    def test_classifica_a_pari_merito(self):
        d, a = _domanda("I", condizione=lambda d, a: d["unita"] == "testo" and len(d["richiesta"]["candidati"]) > 10)
        altro = next(n for n in d["richiesta"]["candidati"] if n != a["vero"])
        alla_pari = dict(a, pari=[a["vero"], altro])        # due prodotti al primo posto: valgono entrambi
        for nome in alla_pari["pari"]:
            g = pilota.valuta(d, alla_pari, _conv(_risposta(risposta="È %s." % nome, fonte="database"), [_query()]), P)
            self.assertTrue(g["corretta"], nome)
            self.assertEqual(g["livello"], 3)
        self.assertFalse(pilota.valuta(d, a, _conv(_risposta(risposta="È %s." % altro), [_query()]), P)["corretta"])
        self.assertFalse(pilota.valuta(d, a, _conv(_risposta(risposta="È il Prodotto Inesistente."), [_query()]),
                                       P)["corretta"])

    def test_in_una_classifica_conta_il_primo_nome(self):
        d, a = _domanda("O", condizione=lambda d, a: d["richiesta"]["specifica"]["tra"] == "mercati")
        altro = next(n for n in d["richiesta"]["candidati"] if n not in a["pari"])
        giusta = _risposta(risposta="%s, davanti a %s." % (a["vero"], altro), fonte="testo")
        self.assertTrue(pilota.valuta(d, a, _conv(giusta), P)["corretta"])
        sbagliata = _risposta(risposta="%s; al secondo posto %s." % (altro, a["vero"]), fonte="testo")
        self.assertFalse(pilota.valuta(d, a, _conv(sbagliata), P)["corretta"])
        g = pilota.valuta(d, a, _conv(_risposta(risposta="%s." % a["vero"], fonte="database"), [_query()]), P)
        self.assertEqual((g["corretta"], g["discesa_superflua"]), (True, a["esito"] == "testo"))

    def test_un_calcolo_non_e_una_lettura_del_database(self):
        d, a = _domanda("F", "testo")
        v = pilota._in_unita(a["vero"], d["unita"])
        senza_from = {"strumento": "esegui_query", "argomenti": {"sql": "SELECT 64.0 / 332"},
                      "risultato": {"righe": 1, "prime": [[0.19]]}}
        calcolo = {"strumento": "calcola", "argomenti": {"espressione": "64 / 332"}, "risultato": {"risultato": 0.19}}
        g = pilota.valuta(d, a, _conv(_risposta(valore=v, unita=d["unita"], fonte="testo"), [senza_from, calcolo]), P)
        self.assertTrue(g["corretta"])
        self.assertEqual((g["usato_database"], g["discesa_superflua"], g["livello"], g["calcoli"], g["fonte_coerente"]),
                         (False, False, 1, 2, True))
        g = pilota.valuta(d, a, _conv(_risposta(valore=v, unita=d["unita"], fonte="database"),
                                      [_query(sql="SELECT 1 + 1")]), P)
        self.assertEqual((g["usato_database"], g["discesa_superflua"], g["livello"], g["calcoli"]), (False, False, 1, 1))
        lettura = {"strumento": "esegui_query", "argomenti": {"sql": "SELECT COUNT(*) FROM shopify_orders"},
                   "risultato": {"righe": 1, "prime": [[1]]}}
        g = pilota.valuta(d, a, _conv(_risposta(valore=v, unita=d["unita"], fonte="database"), [lettura]), P)
        self.assertEqual((g["usato_database"], g["discesa_superflua"], g["livello"], g["calcoli"]), (True, True, 3, 0))

    def test_valore_e_spiegazione(self):
        d, a = _domanda("J")
        v = pilota._in_unita(a["vero"], d["unita"])
        chiave = " ".join(d["attesa"]["chiavi"][0])
        chiamate = [_risolta("database" if a["esito"] == "testo_e_dati" else "testo", a["vero"])]
        g = pilota.valuta(d, a, _conv(_risposta(risposta="Il valore è %s: %s." % (v, chiave), valore=v,
                                                unita=d["unita"]), chiamate), P)
        self.assertEqual((g["corretta"], g["spiegazione"]), (True, True))
        g = pilota.valuta(d, a, _conv(_risposta(risposta="Il valore è %s." % v, valore=v, unita=d["unita"]),
                                      chiamate), P)
        self.assertEqual((g["corretta"], g["spiegazione"]), (True, False))

    def test_arrotondamento_diverso_da_quello_chiesto(self):
        d, a = _domanda("B", condizione=lambda d, a: d["unita"] == "percento" and a["vero"] and
                        round(100 * a["vero"], 1) != round(100 * a["vero"], 2))
        g = pilota.valuta(d, a, _conv(_risposta(valore=round(100 * a["vero"], 1), unita="percento")), P)
        self.assertEqual((g["corretta"], g["quasi"]), (False, True))
        g = pilota.valuta(d, a, _conv(_risposta(valore=round(100 * a["vero"], 2) + 0.3, unita="percento")), P)
        self.assertEqual((g["corretta"], g["quasi"]), (False, False))

    def test_informazione_che_nessuna_fonte_contiene(self):
        d, a = _domanda("M")
        g = pilota.valuta(d, a, _conv(_risposta(tipo="impossibile", risposta="Non risulta da nessuna fonte.")), P)
        self.assertEqual((g["corretta"], g["esito_risposta"]), (True, "corretta"))
        g = pilota.valuta(d, a, _conv(_risposta(risposta="Sono stati 42.", valore=42, unita="numero")), P)
        self.assertEqual((g["corretta"], g["esito_risposta"]), (False, "errata"))
        g = pilota.valuta(d, a, _conv(_risposta(tipo="chiarimento", risposta="Di quale periodo?")), P)
        self.assertEqual((g["corretta"], g["esito_risposta"]), (False, "astenuta"))
        # dire che il dato non c'e' vale anche se il modello non ha usato il tipo previsto
        g = pilota.valuta(d, a, _conv(_risposta(risposta="Il dato non è disponibile nelle fonti.")), P)
        self.assertTrue(g["corretta"])
        g = pilota.valuta(d, a, _conv(_risposta(risposta="Non è disponibile: stimo 3,2%.", valore=3.2)), P)
        self.assertFalse(g["corretta"])

    def test_sbagliare_e_astenersi_sono_esiti_diversi(self):
        d, a = _domanda("C")           # un valore che il testo non riporta
        self.assertEqual(pilota.valuta(d, a, _conv(_risposta(tipo="impossibile")), P)["esito_risposta"], "astenuta")
        sbagliato = _risposta(valore=-1, unita=d["unita"], fonte="testo")
        self.assertEqual(pilota.valuta(d, a, _conv(sbagliato), P)["esito_risposta"], "errata")
        self.assertEqual(pilota.valuta(d, a, _conv(None, stato="rifiuto"), P)["esito_risposta"], "non_conclusa")
        # alla sola wiki manca la fonte per rispondere, al solo database manca il testo
        self.assertTrue(pilota.senza_fonte("solo_testo", d, a))
        self.assertFalse(pilota.senza_fonte("solo_database", d, a))
        testuale, attesa = _domanda("A", condizione=lambda d, a: not d["richiesta"].get("anche_nel_database") and
                                    not d["richiesta"].get("nel_glossario"))
        self.assertTrue(pilota.senza_fonte("solo_database", testuale, attesa))
        # una giacenza per categoria su piu' mesi: per la sola wiki non c'e' in nessun mese, e' senza fonte
        per_categoria, a_k = _domanda("K", condizione=lambda d, a: d["richiesta"]["selezioni"]["prodotto"]["livello"] == "categoria")
        totale, a_t = _domanda("K", condizione=lambda d, a: d["richiesta"]["selezioni"]["prodotto"]["livello"] == "tutti_i_prodotti")
        self.assertEqual((a_k["nel_testo"], a_t["nel_testo"]), (False, True))
        self.assertTrue(pilota.senza_fonte("solo_testo", per_categoria, a_k))
        self.assertFalse(pilota.senza_fonte("solo_testo", totale, a_t))
        self.assertFalse(pilota.senza_fonte("regola_per_eta", per_categoria, a_k))
        self.assertFalse(pilota.senza_fonte("solo_testo", testuale, attesa))
        for cfg in ("proposta", "contratto_discesa_sempre", "router", "a_giudizio", "regola_per_eta"):
            self.assertFalse(pilota.senza_fonte(cfg, d, a) or pilota.senza_fonte(cfg, testuale, attesa))

    def test_conversazione_non_conclusa(self):
        d, a = _domanda("B", "testo")
        for stato in ("rifiuto", "troncata", "senza_risposta", "troppi_turni"):
            g = pilota.valuta(d, a, _conv(None, stato=stato), P)
            self.assertFalse(g["corretta"])
            self.assertIsNone(g["livello"])


class TestStrumentiDelPilota(unittest.TestCase):
    def test_schemi_rigorosi(self):
        vietate = {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf", "minLength",
                   "maxLength", "pattern", "minItems", "maxItems", "$ref"}
        for cfg in pilota.TUTTE:
            for s in pilota.definizioni(cfg, pilota.schema_di(P)):
                self.assertIs(s["strict"], True)
                self.assertTrue(s["description"])
                for sotto in _sottoschemi(s["input_schema"]):
                    self.assertFalse(vietate & set(sotto), (s["name"], sotto))
                    if sotto.get("type") == "object":
                        self.assertIs(sotto["additionalProperties"], False, s["name"])
                        self.assertEqual(sorted(sotto["required"]), sorted(sotto["properties"]), s["name"])
                json.dumps(s)
        risolvi = next(s for s in pilota.definizioni("proposta", pilota.schema_di(P)) if s["name"] == "risolvi")
        livelli = {dim: risolvi["input_schema"]["properties"][dim]["anyOf"][1]["properties"]["livello"]["enum"]
                   for dim in ("tempo", "luogo", "prodotto")}
        self.assertEqual(livelli, pagine_dati.SCHEMA_FRONTMATTER["gerarchie"])

    def test_strumenti_di_ogni_configurazione(self):
        nomi = {cfg: [s["name"] for s in pilota.definizioni(cfg, pilota.schema_di(P))] for cfg in pilota.TUTTE}
        con_contratto = ["leggi_pagina", "risolvi", "esegui_query", "descrivi_tabella", "calcola", "rispondi"]
        libera = ["leggi_pagina", "esegui_query", "descrivi_tabella", "calcola", "rispondi"]
        self.assertEqual(nomi, {"proposta": con_contratto, "contratto_discesa_sempre": con_contratto,
                                "contratto_per_eta": con_contratto, "contratto_senza_freschezza": con_contratto,
                                "router": libera, "a_giudizio": libera, "regola_per_eta": libera,
                                "solo_database": ["esegui_query", "calcola", "rispondi"],
                                "solo_testo": ["leggi_pagina", "calcola", "rispondi"]})
        # il confronto e' tra criteri di discesa: tutte le configurazioni a confronto hanno la wiki, e il solo
        # database ne resta fuori
        self.assertEqual(pilota.CONFIGURAZIONI, ["proposta", "contratto_per_eta", "contratto_discesa_sempre",
                                                 "contratto_senza_freschezza", "router", "regola_per_eta",
                                                 "a_giudizio", "solo_testo"])
        self.assertEqual(pilota.CONFIGURAZIONI[:4], list(pilota.CRITERI))     # i quattro criteri con il contratto
        self.assertNotIn("solo_database", pilota.CONFIGURAZIONI)
        for cfg in pilota.CONFIGURAZIONI:
            self.assertIn("leggi_pagina", nomi[cfg])
        self.assertEqual(set(pilota.ETICHETTE), set(pilota.TUTTE))

    def test_con_il_contratto_cambia_soltanto_il_criterio(self):
        """Le configurazioni con il contratto danno al modello le stesse istruzioni e gli stessi strumenti: non
        puo' sapere quale criterio di discesa e' in uso. Cambia cio' che `risolvi` restituisce."""
        schema = pilota.schema_di(P)
        for cfg in pilota.CRITERI:
            self.assertEqual(pilota.sistema(cfg, P), pilota.sistema("proposta", P), cfg)
            self.assertEqual(pilota.definizioni(cfg, schema), pilota.definizioni("proposta", schema), cfg)
        superata, a_s = _domanda("L")
        fresca, a_f = _domanda("B", "testo", condizione=lambda d, a: d["richiesta"]["selezioni"]["tempo"]["valore"] < "2026-01")
        recente, a_r = _domanda("B", "testo", condizione=lambda d, a: d["richiesta"]["selezioni"]["tempo"]["valore"] == "2026-09"
                                and d["richiesta"]["misura"] in ("numero_ordini", "fatturato", "pezzi_venduti"))

        def risolvi(cfg, d):
            r, sel = d["richiesta"], d["richiesta"]["selezioni"]
            luogo = sel["luogo"] if sel["luogo"].get("valore") else None
            return pilota.Banco(P, cfg).esegui("risolvi", {"pagina": r["pagina"], "misura": r["misura"],
                                                           "tempo": sel["tempo"], "luogo": luogo, "prodotto": None})
        attese = {  # criterio: fonte per (valore superato, mese consolidato, mese recente non cambiato)
            "proposta": ("database", "testo", "testo"), "contratto_discesa_sempre": ("database", "database", "database"),
            "contratto_per_eta": ("database", "testo", "database"),
            "contratto_senza_freschezza": ("testo", "testo", "testo")}
        for cfg, fonti in attese.items():
            esiti = [risolvi(cfg, d) for d in (superata, fresca, recente)]
            self.assertEqual(tuple(e["fonte"] for e in esiti), fonti, cfg)
            # il valore e' quello vero in tutti i casi, tranne il valore superato preso dal testo senza controllo
            giusti = [verita.coincide(e["valore"], a["vero"]) for e, a in zip(esiti, (a_s, a_f, a_r))]
            self.assertEqual(giusti, [cfg != "contratto_senza_freschezza", True, True], cfg)

    def test_istruzioni_di_ogni_configurazione(self):
        t = {cfg: pilota.sistema(cfg, P) for cfg in pilota.TUTTE}
        for testo in t.values():
            self.assertIn("Sei l'assistente del reparto e-commerce di Velaluna", testo)
            self.assertIn("Oggi è venerdì 20 novembre 2026.", testo)
            self.assertIn("`calcola`", testo)
            self.assertIn("`rispondi`", testo)
            self.assertNotIn("%(", testo)
        self.assertIn("Discesa nei dati", t["proposta"])
        self.assertIn("[[politica-di-reso]]", t["proposta"])
        self.assertNotIn("CREATE TABLE", t["proposta"])
        for cfg in ("a_giudizio", "regola_per_eta", "router", "solo_database"):
            self.assertEqual(t[cfg].count("CREATE TABLE"), 16, cfg)
            self.assertIn("CREATE TABLE shopify_orders", t[cfg])
            self.assertIn("caricato ogni notte da Shopify e dal gestionale di magazzino", t[cfg])
            self.assertIn("contiene ciò che è stato registrato fino al 19 novembre 2026", t[cfg])
        for cfg in ("a_giudizio", "regola_per_eta", "router", "solo_database", "solo_testo"):
            self.assertNotIn("contratto", t[cfg])        # senza contratto ne' procedura di discesa
            self.assertNotIn("risolvi", t[cfg])
        self.assertNotIn("[[", t["solo_database"])
        self.assertNotIn("CREATE TABLE", t["solo_testo"])
        self.assertIn("Non hai accesso al database", t["solo_testo"])
        # tutte le configurazioni con il database ricevono le definizioni degli indicatori che la proposta ha nei
        # contratti: senza, un valore diverso potrebbe venire da una definizione non letta e non dalle fonti
        for cfg in ("a_giudizio", "regola_per_eta", "router", "solo_database"):
            for definizione in ("## Tasso di reso", "## Consegna in ritardo", "## Valore medio dell'ordine", "## Giacenza",
                                "Gli ordini annullati non sono contati."):
                self.assertIn(definizione, t[cfg], cfg)
        self.assertNotIn("database", t["solo_testo"].split("Knowledge base")[0])
        # il confronto guidato dice a parole cio' che il contratto dichiara
        self.assertIn("segui le definizioni degli indicatori riportate qui sopra", t["regola_per_eta"])
        for regola in ("I dati degli ultimi tre mesi prima di quella data sono provvisori",
                       "per quelli rispondi con il valore delle tabelle, senza interrogare il database",
                       "dividendo le somme di numeratore e denominatore", "non si somma tra mesi diversi"):
            self.assertIn(regola, t["regola_per_eta"])
            self.assertNotIn(regola, t["a_giudizio"])
        # la regola dice soltanto quando scendere: non invita a verificare «nel dubbio», come nel pilota, dove il
        # modello ricalcolava anche i mesi che la regola stessa dava per consolidati
        self.assertNotIn("ogni volta che hai un dubbio", t["regola_per_eta"])
        # per il resto le configurazioni senza contratto ricevono lo stesso testo: cambia soltanto la regola
        libera = " Scegli tu, domanda per domanda, quale fonte usare."
        for cfg in ("regola_per_eta", "router"):
            self.assertEqual(t[cfg].split("\nProcedura\n")[0].strip(), t["a_giudizio"].replace(libera, "").strip(), cfg)
        self.assertNotIn("\nProcedura\n", t["a_giudizio"])
        # il router decide dalla sola domanda e per i valori scende sempre
        for regola in ("Decidi dalla sola domanda quale fonte usare", "calcolalo sempre dal database, anche se una pagina lo riporta"):
            self.assertIn(regola, t["router"])
        self.assertNotIn("provvisori", t["router"].split("\nProcedura\n")[1])
        # le due regole danno gli stessi avvertimenti su rapporti e giacenze
        for avvertimento in ("dividendo le somme di numeratore e denominatore", "non si somma tra mesi diversi"):
            self.assertIn(avvertimento, t["router"])

    def test_strumenti_fuori_configurazione_rifiutati(self):
        self.assertIn("errore", pilota.Banco(P, "solo_testo").esegui("esegui_query", {"sql": "SELECT 1"}))
        self.assertIn("errore", pilota.Banco(P, "solo_database").esegui("leggi_pagina", {"pagina": "index"}))
        self.assertIn("errore", pilota.Banco(P, "a_giudizio").esegui("risolvi", {"pagina": "x", "misura": "y"}))
        self.assertIn("errore", pilota.Banco(P, "proposta").esegui("rispondi", {}))

    def test_senza_contratto_la_pagina_conserva_testo_e_tabelle(self):
        r = pilota.Banco(P, "a_giudizio").esegui("leggi_pagina", {"pagina": "resi-e-rimborsi"})
        for atteso in ("tipo: pagina_con_dati", "compilata_il: 2026-10-31", "| 2026-09 |", "## Avvertenze"):
            self.assertIn(atteso, r["testo"])
        for assente in ("contratto", "misure:", "espressione", "dipende_da", "viste_testo"):
            self.assertNotIn(assente, r["testo"])
        self.assertIn("errore", pilota.Banco(P, "solo_testo").esegui("leggi_pagina", {"pagina": "inesistente"}))

    def test_nella_proposta_il_frontmatter_porta_il_contratto(self):
        banco = pilota.Banco(P, "proposta")
        r = banco.esegui("leggi_pagina", {"pagina": "resi-e-rimborsi", "parte": "frontmatter"})
        self.assertIn("contratto:", r["testo"])
        self.assertNotIn("| 2026-09 |", r["testo"])
        self.assertNotIn("| 2026-09 |", banco.esegui("leggi_pagina", {"pagina": "resi-e-rimborsi",
                                                                    "parte": "prosa"})["testo"])

    def test_risolvi_con_argomenti_nulli(self):
        banco = pilota.Banco(P, "proposta")
        marzo = {"livello": "mese", "valore": "2026-03"}
        r = banco.esegui("risolvi", {"pagina": "clienti-e-riacquisti", "misura": "nuovi_clienti", "tempo": marzo,
                                     "luogo": {"livello": "mercato", "valore": "DACH"}, "prodotto": None})
        self.assertEqual(r["valore"], P["dati"].valore("nuovi_clienti", _sel("2026-03", "DACH")))
        self.assertEqual(r["fonte"], "testo")
        tutti = banco.esegui("risolvi", {"pagina": "clienti-e-riacquisti", "misura": "nuovi_clienti", "tempo": marzo,
                                         "luogo": None, "prodotto": None})
        self.assertEqual(tutti["valore"], P["dati"].valore("nuovi_clienti", _sel("2026-03")))
        # senza periodo: dove il contratto non dichiara un valore predefinito si chiede, altrimenti lo si dichiara
        senza_periodo = banco.esegui("risolvi", {"pagina": "spedizioni-e-consegne", "misura": "spedizioni",
                                                 "tempo": None, "luogo": None, "prodotto": None})
        self.assertEqual(senza_periodo["esito"], "chiarimento")
        predefinito = banco.esegui("risolvi", {"pagina": "vendite-online", "misura": "numero_ordini",
                                               "tempo": None, "luogo": None, "prodotto": None})
        self.assertEqual(predefinito["valore"], P["dati"].valore("numero_ordini", _sel("2026-10")))
        self.assertIn("ottobre 2026", predefinito["assunzioni"][0])

    def test_risolvi_riconosce_livelli_e_nomi(self):
        banco = pilota.Banco(P, "proposta")
        settembre = {"livello": "mese", "valore": "2026-09"}

        def risolvi(pagina, misura, luogo=None, prodotto=None, tempo=settembre):
            return banco.esegui("risolvi", {"pagina": pagina, "misura": misura, "tempo": tempo, "luogo": luogo,
                                            "prodotto": prodotto})
        # un paese e' un dettaglio piu' fine del mercato: si legge dal database
        paese = risolvi("vendite-online", "fatturato", {"livello": "paese", "valore": "germania"})
        self.assertEqual((paese["fonte"], paese["valore"]),
                         ("database", P["dati"].valore("fatturato", dict(_sel("2026-09"), luogo={
                             "livello": "paese", "valore": "Germania"}))))
        # categoria, prodotto e variante, scritti anche in modo diverso da come sono registrati
        for livello, scritto, registrato in (("categoria", "felpe", "Felpe"), ("prodotto", "felpa maestrale", "Felpa Maestrale"),
                                             ("variante", "fe mae m", "FE-MAE-M")):
            r = risolvi("vendite-online", "pezzi_venduti", prodotto={"livello": livello, "valore": scritto})
            self.assertEqual(r["valore"], P["dati"].valore("pezzi_venduti", _sel("2026-09", prodotto={
                "livello": livello, "valore": registrato})), livello)
        # un nome che non esiste, o messo al livello sbagliato, da' un errore con i nomi ammessi
        errore = risolvi("vendite-online", "fatturato", {"livello": "mercato", "valore": "Germania"})["errore"]
        self.assertIn("DACH", errore)
        self.assertIn("errore", risolvi("vendite-online", "fatturato", prodotto={"livello": "prodotto", "valore": "Felpa Inesistente"}))
        # le giacenze non hanno un mercato, e gli ordini non hanno un prodotto: la richiesta non e' risolvibile
        self.assertIn("errore", risolvi("scorte-di-magazzino", "pezzi_in_giacenza", {"livello": "mercato", "valore": "Italia"}))
        self.assertIn("errore", risolvi("vendite-online", "numero_ordini", prodotto={"livello": "categoria", "valore": "Felpe"}))
        # una giacenza senza rilevazione non vale zero: non ha un valore
        novembre = risolvi("scorte-di-magazzino", "pezzi_in_giacenza", tempo={"livello": "mese", "valore": "2026-11"})
        self.assertEqual(novembre["esito"], "nessun_valore")
        self.assertNotIn("valore", novembre)
        ottobre = risolvi("scorte-di-magazzino", "pezzi_in_giacenza", tempo={"livello": "mese", "valore": "2026-10"})
        self.assertEqual((ottobre["fonte"], ottobre["valore"]),
                         ("database", P["dati"].valore("pezzi_in_giacenza", _sel("2026-10"))))
        # un periodo che comincia dopo la data dei dati viene rifiutato
        self.assertIn("errore", risolvi("vendite-online", "fatturato", tempo={"livello": "mese", "valore": "2026-12"}))

    def test_un_valore_superato_viene_letto_dal_database(self):
        d, a = _domanda("L")
        r, sel = d["richiesta"], d["richiesta"]["selezioni"]
        esito = pilota.Banco(P, "proposta").esegui("risolvi", {
            "pagina": r["pagina"], "misura": r["misura"], "tempo": sel["tempo"], "luogo": sel["luogo"], "prodotto": None})
        self.assertEqual(esito["fonte"], "database")
        self.assertTrue(verita.coincide(esito["valore"], a["vero"]))
        dal_testo = verita.valore_dalla_pagina(P["wiki"][r["pagina"]], r["misura"], sel)
        self.assertFalse(verita.coincide(dal_testo, a["vero"]))

    def test_il_controllo_di_freschezza_su_tutte_le_celle(self):
        """Per ogni valore riportato nelle pagine, `risolvi` risponde dal testo se e soltanto se il valore e'
        ancora quello vero: rileva tutte le celle cambiate dopo la compilazione e nessuna in piu'."""
        banco = pilota.Banco(P, "proposta")
        dal_testo = dal_database = 0
        for nome, pag in P["wiki"].items():
            for misura, celle in pag.viste.items():
                for (mese, colonna), valore in celle.items():
                    mercato = None if colonna == semantica.ETICHETTA_TOTALE else colonna
                    esito = banco.esegui("risolvi", {
                        "pagina": nome, "misura": misura, "tempo": {"livello": "mese", "valore": mese},
                        "luogo": {"livello": "mercato", "valore": mercato} if mercato else None, "prodotto": None})
                    vero = P["dati"].valore(misura, _sel(mese, mercato))
                    self.assertTrue(verita.coincide(esito["valore"], vero), (nome, misura, mese, colonna))
                    self.assertEqual(esito["fonte"] == "testo", verita.coincide(valore, vero), (nome, misura, mese, colonna))
                    dal_testo += esito["fonte"] == "testo"
                    dal_database += esito["fonte"] == "database"
        self.assertEqual((dal_testo, dal_database), (1132, 8))

    def test_argomenti_sbagliati_danno_un_errore_e_non_un_eccezione(self):
        banco = pilota.Banco(P, "proposta")
        for nome, argomenti in (("risolvi", {"pagina": "resi-e-rimborsi"}), ("risolvi", {}),
                                ("risolvi", {"pagina": "resi-e-rimborsi", "misura": "inesistente", "tempo": None,
                                             "luogo": None, "prodotto": None}),
                                ("risolvi", {"pagina": "politica-di-reso", "misura": "x"}),
                                ("leggi_pagina", {}), ("esegui_query", {"sql": "DELETE FROM shopify_orders"}),
                                ("esegui_query", {"sql": "SELECT * FROM sqlite_master"}),
                                ("descrivi_tabella", {"tabella": "inesistente"})):
            self.assertIn("errore", banco.esegui(nome, argomenti), (nome, argomenti))

    def test_le_pagine_tornano_come_testo_e_il_resto_in_json(self):
        self.assertEqual(pilota.contenuto("leggi_pagina", {"pagina": "x", "testo": "# Titolo\n"}), "# Titolo\n")
        self.assertEqual(json.loads(pilota.contenuto("leggi_pagina", {"errore": "pagina inesistente"})),
                         {"errore": "pagina inesistente"})
        self.assertEqual(json.loads(pilota.contenuto("esegui_query", {"righe": [[1, "à"]]})), {"righe": [[1, "à"]]})


class TestConversazione(unittest.TestCase):
    FINALE = dict(_risposta(risposta="Entro 30 giorni.", fonte="testo"))

    def test_risposta_finale(self):
        copione = Copione(_passo(_usa("leggi_pagina", pagina="politica-di-reso", parte="completa")),
                          _passo(_usa("rispondi", **self.FINALE)))
        c = _conversa(copione)
        self.assertEqual((c["stato"], c["turni"], c["risposta"]), ("ok", 2, self.FINALE))
        self.assertEqual([x["strumento"] for x in c["chiamate"]], ["leggi_pagina"])
        self.assertEqual(c["uso"], {"ingresso": 20, "uscita": 10, "cache_scritti": 0, "cache_letti": 0})
        ruoli = [m["role"] for m in copione.richieste[1]]
        self.assertEqual(ruoli, ["user", "assistant", "user"])
        risultato = copione.richieste[1][2]["content"][0]
        self.assertEqual((risultato["type"], risultato["is_error"]), ("tool_result", False))
        self.assertTrue(risultato["content"].startswith("---\n"))      # la pagina, non una stringa JSON

    def test_piu_strumenti_nello_stesso_passo(self):
        primo = _passo(_usa("leggi_pagina", pagina="politica-di-reso", parte="prosa"),
                       _usa("descrivi_tabella", tabella="shopify_refunds"))
        copione = Copione(primo, _passo(_usa("rispondi", **self.FINALE)))
        c = _conversa(copione)
        risultati = copione.richieste[1][2]["content"]       # tutti nello stesso messaggio, nell'ordine delle chiamate
        self.assertEqual([r["tool_use_id"] for r in risultati], [b.id for b in primo.content])
        self.assertEqual(len(c["chiamate"]), 2)
        self.assertIn("amount", [c["colonna"] for c in json.loads(risultati[1]["content"])["colonne"]])

    def test_errore_di_uno_strumento(self):
        copione = Copione(_passo(_usa("esegui_query", sql="DELETE FROM shopify_orders")),
                          _passo(_usa("rispondi", **self.FINALE)))
        c = _conversa(copione)
        risultato = copione.richieste[1][2]["content"][0]
        self.assertTrue(risultato["is_error"])
        self.assertIn("errore", json.loads(risultato["content"]))
        self.assertEqual(c["stato"], "ok")

    def test_sollecito_e_poi_senza_risposta(self):
        copione = Copione(_passo(pilota.Blocco("text", text="La risposta è 30 giorni."), stop="end_turn"))
        c = _conversa(copione)
        self.assertEqual((c["stato"], c["turni"], c["risposta"]), ("senza_risposta", 2, None))
        self.assertIn("rispondi", copione.richieste[1][-1]["content"])
        self.assertEqual(c["testi"], ["La risposta è 30 giorni."] * 2)

    def test_dopo_il_sollecito_il_modello_puo_concludere(self):
        copione = Copione(_passo(pilota.Blocco("text", text="Ho finito."), stop="end_turn"),
                          _passo(_usa("rispondi", **self.FINALE)))
        self.assertEqual(_conversa(copione)["stato"], "ok")

    def test_rifiuto_e_risposta_troncata(self):
        self.assertEqual(_conversa(Copione(_passo(stop="refusal")))["stato"], "rifiuto")
        self.assertEqual(_conversa(Copione(_passo(pilota.Blocco("text", text="…"), stop="max_tokens")))["stato"],
                         "troncata")

    def test_limite_di_passi(self):
        copione = Copione(_passo(_usa("descrivi_tabella", tabella="shopify_refunds")))
        c = _conversa(copione, max_turni=3)
        self.assertEqual((c["stato"], c["turni"], len(c["chiamate"])), ("troppi_turni", 3, 3))

    def test_strumento_di_un_altra_configurazione(self):
        copione = Copione(_passo(_usa("esegui_query", sql="SELECT 1")), _passo(_usa("rispondi", **self.FINALE)))
        c = _conversa(copione, configurazione="solo_testo")
        self.assertIn("errore", c["chiamate"][0]["risultato"])
        self.assertFalse(pilota.valuta(*_domanda("B", "testo"), c, P)["usato_database"])

    def test_lo_strumento_di_calcolo_e_uguale_in_ogni_configurazione(self):
        for cfg in pilota.TUTTE:
            copione = Copione(_passo(_usa("calcola", espressione="(12 + 30) / 4")), _passo(_usa("rispondi", **self.FINALE)))
            c = _conversa(copione, configurazione=cfg)
            self.assertEqual(c["chiamate"][0]["risultato"], {"risultato": 10.5}, cfg)
            self.assertEqual(c["query_sul_database"], {}, cfg)       # nessuna lettura del database

    def test_le_query_eseguite_sul_database_vengono_contate(self):
        """Anche quelle che `risolvi` esegue da se': il controllo di freschezza e il calcolo del valore."""
        d, _a = _domanda("L")
        r, sel = d["richiesta"], d["richiesta"]["selezioni"]
        risolvi = _usa("risolvi", pagina=r["pagina"], misura=r["misura"], tempo=sel["tempo"], luogo=sel["luogo"],
                       prodotto=None)
        c = _conversa(Copione(_passo(risolvi), _passo(_usa("rispondi", **self.FINALE))), domanda=d)
        self.assertGreaterEqual(c["query_sul_database"]["controllo"], 1)
        self.assertGreaterEqual(c["query_sul_database"]["completa"], 1)
        sql = "SELECT COUNT(*) FROM shopify_orders"
        c = _conversa(Copione(_passo(_usa("esegui_query", sql=sql)), _passo(_usa("rispondi", **self.FINALE))),
                      configurazione="regola_per_eta")
        self.assertEqual(c["query_sul_database"], {"completa": 1})

    def test_una_query_scritta_dal_modello_legge_le_tabelle_di_shopify(self):
        sql = ("SELECT COUNT(*) FROM shopify_orders o JOIN shopify_market_regions r ON r.country_code = "
               "o.shipping_country_code WHERE r.country_name = 'Germania' AND o.created_at BETWEEN '2026-09-01' "
               "AND '2026-09-30' AND o.cancelled_at IS NULL")
        copione = Copione(_passo(_usa("esegui_query", sql=sql)), _passo(_usa("rispondi", **self.FINALE)))
        c = _conversa(copione, configurazione="solo_database")
        atteso = P["dati"].valore("numero_ordini", dict(_sel("2026-09"), luogo={"livello": "paese", "valore": "Germania"}))
        self.assertEqual(c["chiamate"][0]["risultato"]["prime"], [[atteso]])


class TestEsecuzione(unittest.TestCase):
    def setUp(self):
        self.campione = mod_domande.campione(P["domande"], 3)
        self.cartella = os.path.join(_TMP.name, "risultati", "ecommerce")

    def _principale(self, *argomenti):
        uscita = io.StringIO()
        with contextlib.redirect_stdout(uscita):
            codice = pilota.principale(list(argomenti), radice=_TMP.name)
        return codice, uscita.getvalue()

    def test_proposta_con_il_modello_simulato(self):
        e = pilota.esegui(P, pilota.Simulato(), ["simulato"], ["proposta"], P["domande"])
        r = pilota.riepiloga(e["righe"])[0]
        self.assertEqual(r["con_la_fonte_necessaria"],
                         {"domande": 478, "corrette": 478, "errate": 0, "astenute": 0, "non_concluse": 0})
        self.assertEqual(r["categorie_mirate"],
                         {"domande": 15, "corrette": 15, "errate": 0, "astenute": 0, "non_concluse": 0})
        self.assertEqual(r["senza_la_fonte_necessaria"]["domande"], 0)
        self.assertEqual((r["mancate_discese"], r["discese_superflue"]), (0, 0))
        self.assertEqual(r["stati"], {"ok": 493})
        # le query che `risolvi` esegue sul database sono contate: controlli di freschezza e calcoli dei valori
        self.assertEqual(set(r["query_eseguite_sul_database"]), {"controllo", "completa", "metadati"})
        coerenti, con_valore = r["fonte_dichiarata_coerente"].split("/")
        self.assertEqual(coerenti, con_valore)
        self.assertEqual(sum(r["risposte_per_livello"].values()), int(con_valore))
        self.assertEqual(r["spiegazioni_presenti"], "16/16")

    def test_il_modello_simulato_non_presume_chi_sbaglia(self):
        """Dove una configurazione ha la fonte necessaria, il modello simulato risponde giusto in tutte. Fa
        eccezione il criterio senza controllo di freschezza, in cui e' lo strumento a restituire i valori
        superati: sono le quindici domande il cui valore e' cambiato dopo la compilazione."""
        e = pilota.esegui(P, pilota.Simulato(), ["simulato"], pilota.TUTTE, P["domande"])
        r = {x["configurazione"]: x for x in pilota.riepiloga(e["righe"])}
        self.assertEqual(set(r), set(pilota.TUTTE))
        for cfg, x in r.items():
            a, m = x["con_la_fonte_necessaria"], x["categorie_mirate"]
            if cfg == "contratto_senza_freschezza":
                self.assertEqual((a["errate"], m["errate"], a["errate"] + m["errate"]), (6, 9, 15))
                continue
            self.assertEqual((a["corrette"], a["errate"]), (a["domande"], 0), cfg)
        # a parita' di contratto il criterio cambia quante volte si scende, non la correttezza
        discese = {cfg: r[cfg]["query_eseguite_sul_database"].get("completa", 0) for cfg in pilota.CRITERI}
        self.assertLess(discese["proposta"], discese["contratto_per_eta"])
        self.assertLess(discese["contratto_per_eta"], discese["contratto_discesa_sempre"])
        self.assertEqual(r["contratto_discesa_sempre"]["risposte_per_livello"]["1"], 0)
        self.assertGreater(r["contratto_discesa_sempre"]["discese_superflue"], 150)
        self.assertEqual(r["proposta"]["discese_superflue"], 0)
        # il riuso del testo: con la condotta ideale la proposta non tocca il database nelle 183 domande a cui
        # basta un valore delle tabelle, chi scende sempre lo tocca ogni volta, chi non lo ha non puo' toccarlo
        bastava = sum(1 for x in e["righe"] if x["configurazione"] == "proposta" and pilota.bastava_il_testo(x))
        self.assertEqual(bastava, 183)
        self.assertEqual(r["proposta"]["bastava_il_testo"], {"domande": 183, "risposte_senza_database": 183})
        self.assertEqual(r["contratto_discesa_sempre"]["bastava_il_testo"],
                         {"domande": 183, "risposte_senza_database": 0})
        self.assertEqual(r["router"]["bastava_il_testo"], {"domande": 183, "risposte_senza_database": 0})
        self.assertEqual(r["solo_testo"]["bastava_il_testo"], {"domande": 183, "risposte_senza_database": 183})
        self.assertLess(r["contratto_per_eta"]["bastava_il_testo"]["risposte_senza_database"], 183)
        # il router non legge le tabelle delle pagine: per i valori va sempre al database
        self.assertEqual(r["router"]["risposte_per_livello"]["1"], 0)
        self.assertGreater(r["router"]["discese_superflue"], 150)
        self.assertEqual(r["solo_database"]["senza_la_fonte_necessaria"],
                         {"domande": 51, "corrette": 0, "errate": 0, "astenute": 51, "non_concluse": 0})
        self.assertEqual(r["solo_testo"]["senza_la_fonte_necessaria"]["domande"], 190)
        # per la sola wiki la categoria L non e' risolvibile, e nemmeno le giacenze per categoria della K
        self.assertEqual(r["solo_testo"]["categorie_mirate"]["domande"], 3)
        # le configurazioni senza contratto fanno piu' query: la guidata ricalcola i mesi provvisori
        self.assertGreater(sum(r["regola_per_eta"]["query_eseguite_sul_database"].values()), 0)
        self.assertNotIn("controllo", r["regola_per_eta"]["query_eseguite_sul_database"])

    def test_le_altre_configurazioni_usano_soltanto_i_loro_strumenti(self):
        e = pilota.esegui(P, pilota.Simulato(), ["simulato"],
                          ["a_giudizio", "regola_per_eta", "router", "solo_database", "solo_testo"], self.campione)
        r = {x["configurazione"]: x for x in pilota.riepiloga(e["righe"])}
        self.assertEqual(set(r["solo_testo"]["chiamate_agli_strumenti"]), {"leggi_pagina"})
        self.assertEqual(set(r["solo_database"]["chiamate_agli_strumenti"]), {"esegui_query"})
        self.assertEqual(set(r["regola_per_eta"]["chiamate_agli_strumenti"]), {"leggi_pagina", "esegui_query"})
        self.assertEqual(set(r["router"]["chiamate_agli_strumenti"]), {"leggi_pagina", "esegui_query"})
        self.assertLess(r["router"]["chiamate_agli_strumenti"]["leggi_pagina"],
                        r["regola_per_eta"]["chiamate_agli_strumenti"]["leggi_pagina"])
        self.assertIsNone(r["solo_database"]["discese_superflue"])
        self.assertEqual(r["solo_testo"]["risposte_per_livello"]["2"] + r["solo_testo"]["risposte_per_livello"]["3"], 0)
        # senza le pagine manca la conoscenza testuale che non e' anche nel database: l'esito e' deciso in partenza
        # e viene riportato a parte
        solo_testo = sum(1 for d in self.campione if d["categoria"] == "A" and not d["richiesta"].get("anche_nel_database")
                         and not d["richiesta"].get("nel_glossario"))
        di_a = r["solo_database"]["per_categoria"]["A"]
        self.assertEqual({k: di_a[k] for k in ("domande", "corrette", "errate", "astenute", "non_concluse")},
                         {"domande": 3, "corrette": 3 - solo_testo, "errate": 0, "astenute": solo_testo, "non_concluse": 0})
        self.assertEqual(di_a["senza_la_fonte_necessaria"], solo_testo)
        self.assertEqual(di_a["query_complete"], sum((x.get("query_sul_database") or {}).get("completa", 0)
                                                     for x in e["righe"] if x["configurazione"] == "solo_database"
                                                     and x["categoria"] == "A"))
        self.assertGreater(di_a["passi_medi"], 0)
        self.assertEqual(r["solo_database"]["senza_la_fonte_necessaria"]["domande"], solo_testo)
        for x in r.values():
            totale = sum(x[k]["domande"] for k in ("con_la_fonte_necessaria", "categorie_mirate",
                                                    "senza_la_fonte_necessaria"))
            self.assertEqual(totale, x["conversazioni"])

    def test_ripresa_e_impronta(self):
        percorso = os.path.join(_TMP.name, "ripresa.jsonl")
        argomenti = (P, pilota.Simulato(), ["simulato"], ["proposta", "solo_testo"], self.campione)
        prima = pilota.esegui(*argomenti, percorso=percorso)
        n = len(prima["righe"])
        self.assertEqual((n, prima["riusate"]), (2 * len(self.campione), 0))
        with open(percorso, "a", encoding="utf-8") as f:
            f.write('{"modello": "simulato", "configur')          # una riga rimasta a meta'
        seconda = pilota.esegui(*argomenti, percorso=percorso)
        self.assertEqual((len(seconda["righe"]), seconda["riusate"]), (n, n))
        self.assertEqual(len(pilota.leggi_righe(percorso)), n)
        self.assertEqual(pilota.riepiloga(prima["righe"]), pilota.riepiloga(seconda["righe"]))
        self.assertEqual({x["quando"][:4] for x in seconda["righe"]}, {x["quando"][:4] for x in prima["righe"]})
        # se cambia cio' che il modello riceve, qui il numero massimo di passi, le conversazioni non si riusano
        terza = pilota.esegui(*argomenti, percorso=percorso, max_turni=7)
        self.assertEqual((len(terza["righe"]), terza["riusate"]), (n, 0))
        self.assertEqual(len({x["impronta"] for x in pilota.leggi_righe(percorso)}), 4)

    def test_impronta(self):
        base = pilota.impronta("istruzioni", [{"name": "a"}], "medium", 10)
        self.assertEqual(base, pilota.impronta("istruzioni", [{"name": "a"}], "medium", 10))
        for altra in (pilota.impronta("istruzioni.", [{"name": "a"}], "medium", 10),
                      pilota.impronta("istruzioni", [{"name": "b"}], "medium", 10),
                      pilota.impronta("istruzioni", [{"name": "a"}], "high", 10),
                      pilota.impronta("istruzioni", [{"name": "a"}], "medium", 8)):
            self.assertNotEqual(base, altra)

    def test_in_parallelo_come_in_sequenza(self):
        a = pilota.esegui(P, pilota.Simulato(), ["simulato"], pilota.CONFIGURAZIONI, self.campione)
        b = pilota.esegui(P, pilota.Simulato(), ["simulato"], pilota.CONFIGURAZIONI, self.campione, paralleli=4)
        self.assertEqual(len(b["righe"]), len(pilota.CONFIGURAZIONI) * len(self.campione))
        self.assertEqual(_riepilogo(a["righe"]), _riepilogo(b["righe"]))
        # in parallelo ogni filo ha il proprio risolutore e ripete il controllo di freschezza: le query di
        # controllo contate sono di piu', mai di meno
        def controlli(righe):
            return sum(x["query_eseguite_sul_database"].get("controllo", 0) for x in pilota.riepiloga(righe))
        self.assertGreaterEqual(controlli(b["righe"]), controlli(a["righe"]))
        self.assertGreater(controlli(a["righe"]), 0)

    def test_un_errore_in_parallelo_ferma_la_prova(self):
        class Guasto(pilota.Simulato):
            def crea(self, modello, testo_sistema, strumenti_api, messaggi, contesto=None):
                if contesto["domanda"]["id"] == self_campione[5]["id"]:
                    raise RuntimeError("servizio non raggiungibile")
                return super().crea(modello, testo_sistema, strumenti_api, messaggi, contesto)
        self_campione = self.campione
        percorso = os.path.join(_TMP.name, "guasto.jsonl")
        with self.assertRaises(RuntimeError):
            pilota.esegui(P, Guasto(), ["simulato"], ["proposta"], self.campione, percorso=percorso, paralleli=3)
        fatte = len(pilota.leggi_righe(percorso))
        self.assertTrue(0 < fatte < len(self.campione))
        # tolto il guasto, la prova riprende da dove si era fermata
        e = pilota.esegui(P, pilota.Simulato(), ["simulato"], ["proposta"], self.campione, percorso=percorso)
        self.assertEqual((len(e["righe"]), e["riusate"]), (len(self.campione), fatte))

    def test_tetto_di_spesa(self):
        e = pilota.esegui(P, pilota.Simulato(), ["claude-haiku-5-5"], ["solo_testo"], self.campione,
                          tetto_dollari=1e-9)
        self.assertEqual((len(e["righe"]), e["sospese"]), (1, len(self.campione) - 1))
        self.assertGreater(e["speso"], 0)

    def test_spesa_dal_listino(self):
        uso = {"ingresso": 10 ** 6, "uscita": 10 ** 6, "cache_scritti": 10 ** 6, "cache_letti": 10 ** 6}
        self.assertAlmostEqual(pilota.costo("claude-haiku-5-5", uso), 0.10 + 0.50 + 0.125 + 0.01)
        self.assertAlmostEqual(pilota.costo("claude-opus-5-5", uso), 4.00 + 20.00 + 5.00 + 0.20)
        self.assertIsNone(pilota.costo("modello-senza-prezzo", uso))

    def test_stima(self):
        s = pilota.stima(P, ["claude-haiku-5-5", "modello-senza-prezzo"], ["proposta"], self.campione)
        basso, alto = s["dollari"]["claude-haiku-5-5"]
        self.assertTrue(0 < basso < alto)
        self.assertNotIn("modello-senza-prezzo", s["dollari"])
        self.assertEqual(s["conversazioni"], 2 * len(self.campione))
        self.assertGreaterEqual(s["chiamate_per_modello"], 2 * len(self.campione))

    def test_senza_conferma_non_si_chiama_nessun_modello(self):
        class Vietato:
            def __init__(self, *a, **k):
                raise AssertionError("senza --conferma il fornitore reale non va nemmeno creato")
        with mock.patch.dict(pilota.FORNITORI, {"anthropic": Vietato}):
            codice, testo = self._principale("--fornitore", "anthropic", "--modelli", "claude-haiku-5-5",
                                             "--per-categoria", "2", "--etichetta", "piano")
        self.assertEqual(codice, 0)
        self.assertIn("Nessuna chiamata eseguita", testo)
        self.assertIn("spesa indicativa tra", testo)
        self.assertFalse(os.path.exists(os.path.join(self.cartella, "pilota_anthropic_piano.jsonl")))

    def test_prova_simulata_e_rivalutazione(self):
        codice, _testo = self._principale("--per-categoria", "2", "--etichetta", "prova")
        self.assertEqual(codice, 0)
        riepilogo = os.path.join(self.cartella, "pilota_simulato_prova_riepilogo.json")
        with open(riepilogo, encoding="utf-8") as f:
            prima = json.load(f)
        self.assertIn("non misurano", prima["nota"])
        self.assertEqual(len(prima["risultati"]), 8)
        # il riepilogo elenca le configurazioni nell'ordine del confronto
        self.assertEqual([x["configurazione"] for x in prima["risultati"]], pilota.CONFIGURAZIONI)
        self.assertTrue(all(x["etichetta"] == pilota.ETICHETTE[x["configurazione"]] for x in prima["risultati"]))
        codice, testo = self._principale("--etichetta", "prova", "--rivaluta")
        self.assertEqual(codice, 0)
        self.assertIn("Conversazioni rilette", testo)
        with open(riepilogo, encoding="utf-8") as f:
            dopo = json.load(f)
        self.assertEqual(prima["risultati"], dopo["risultati"])
        self.assertEqual({len(x["impronte"]) for x in dopo["risultati"]}, {1})
        # la rivalutazione conserva i dati dell'esecuzione, e dice quando le conversazioni sono state fatte
        self.assertTrue(dopo["rivalutato"])
        self.assertEqual(dopo["eseguito_il"], prima["scritto_il"])
        for chiave in ("domande", "ripetizioni", "riusate", "non_aperte_per_tetto_di_spesa"):
            self.assertEqual(dopo[chiave], prima[chiave], chiave)
        codice, _testo = self._principale("--etichetta", "prova", "--rivaluta")      # una seconda volta
        with open(riepilogo, encoding="utf-8") as f:
            ancora = json.load(f)
        self.assertEqual(ancora["eseguito_il"], prima["scritto_il"])
        self.assertEqual(ancora["domande"], prima["domande"])

    def test_la_rivalutazione_riporta_i_giudizi_nel_file_delle_conversazioni(self):
        """Dopo una correzione del criterio di giudizio, il file delle conversazioni e il riepilogo devono dire la
        stessa cosa. Cambiano soltanto le righe il cui giudizio e' cambiato, e in quelle soltanto il giudizio."""
        codice, _testo = self._principale("--per-categoria", "1", "--configurazioni", "proposta", "solo_testo",
                                          "--etichetta", "giudizi")
        self.assertEqual(codice, 0)
        percorso = os.path.join(self.cartella, "pilota_simulato_giudizi.jsonl")
        with open(percorso, encoding="utf-8") as f:
            originali = f.readlines()
        self.assertEqual(len(originali), 30)
        codice, testo = self._principale("--etichetta", "giudizi", "--rivaluta")
        self.assertIn("Giudizi cambiati e riscritti nel file: 0", testo)       # nulla da cambiare: file intatto
        with open(percorso, encoding="utf-8") as f:
            self.assertEqual(f.readlines(), originali)
        # un giudizio scritto con un criterio diverso: la rivalutazione lo corregge, e soltanto quello
        guasta = json.loads(originali[3])
        self.assertTrue(guasta["giudizio"]["corretta"])
        guasta["giudizio"] = dict(guasta["giudizio"], corretta=False, esito_risposta="errata")
        con_il_guasto = list(originali)
        con_il_guasto[3] = json.dumps(guasta, ensure_ascii=False, default=str) + "\n"
        with open(percorso, "w", encoding="utf-8") as f:
            f.writelines(con_il_guasto + ["{riga rimasta a meta'"])
        codice, testo = self._principale("--etichetta", "giudizi", "--rivaluta")
        self.assertEqual(codice, 0)
        self.assertIn("Giudizi cambiati e riscritti nel file: 1", testo)
        with open(percorso, encoding="utf-8") as f:
            dopo = f.readlines()
        self.assertEqual(dopo[:3] + dopo[4:30], originali[:3] + originali[4:])
        self.assertEqual(json.loads(dopo[3]), json.loads(originali[3]))
        self.assertEqual(dopo[30], "{riga rimasta a meta'")                     # le righe non lette restano

    def test_tempo_mediano_nel_riepilogo(self):
        """Una conversazione rimasta ferma per ore sposta la media dei tempi, non la mediana."""
        righe = [dict(x) for x in pilota.esegui(P, pilota.Simulato(), ["simulato"], ["solo_testo"],
                                                 self.campione[:5])["righe"]]
        for i, x in enumerate(righe):
            x["secondi"] = 30000.0 if i == 0 else 6.0 + i
        r = pilota.riepiloga(righe)[0]
        self.assertEqual(r["secondi_mediani"], 9.0)        # 7, 8, 9, 10 e la conversazione rimasta ferma
        self.assertGreater(r["secondi_medi"], 6000)

    def test_rivalutazione_dopo_un_cambio_di_istruzioni(self):
        """Se nel file ci sono conversazioni fatte con istruzioni diverse, valgono soltanto le piu' recenti."""
        percorso = os.path.join(self.cartella, "pilota_simulato_cambio.jsonl")
        os.makedirs(self.cartella, exist_ok=True)
        if os.path.exists(percorso):
            os.remove(percorso)
        argomenti = (P, pilota.Simulato(), ["simulato"], ["solo_testo"])
        pilota.esegui(*argomenti, self.campione, percorso=percorso, max_turni=7)
        pilota.esegui(*argomenti, self.campione[:5], percorso=percorso)       # altra impronta, poche domande
        codice, testo = self._principale("--etichetta", "cambio", "--rivaluta")
        self.assertEqual(codice, 0)
        self.assertIn("Conversazioni rilette da risultati/ecommerce/pilota_simulato_cambio.jsonl: 5\n", testo)

    def test_con_conferma_ripresa_tetto_e_file_messo_da_parte(self):
        class Finto(pilota.Simulato):       # al posto del fornitore reale: nessuna chiamata in rete
            def __init__(self, sforzo=None):
                super().__init__()
                self.sforzo = sforzo
        comune = ("--fornitore", "anthropic", "--modelli", "claude-haiku-5-5", "--configurazioni", "proposta",
                  "--per-categoria", "1", "--conferma")
        percorso = os.path.join(self.cartella, "pilota_anthropic_ciclo.jsonl")
        with mock.patch.dict(pilota.FORNITORI, {"anthropic": Finto}):
            codice, testo = self._principale(*comune, "--etichetta", "ciclo")
            self.assertEqual(codice, 0, testo)
            self.assertEqual(len(pilota.leggi_righe(percorso)), 15)
            codice, testo = self._principale(*comune, "--etichetta", "ciclo")
            self.assertEqual(codice, 0, testo)
            self.assertIn("riprese dai risultati già scritti: 15", testo)
            self.assertEqual(len(pilota.leggi_righe(percorso)), 15)
            codice, testo = self._principale(*comune, "--etichetta", "ciclo", "--ricomincia")
            self.assertEqual(codice, 0, testo)
            self.assertNotIn("riprese", testo)
            copie = [f for f in os.listdir(self.cartella) if f.startswith("pilota_anthropic_ciclo_2")]
            self.assertEqual(len(copie), 1)                     # le conversazioni pagate non vengono cancellate
            codice, testo = self._principale(*comune, "--etichetta", "tetto", "--tetto-dollari", "0.0000001")
            self.assertEqual(codice, 3, testo)
            self.assertIn("Tetto di spesa raggiunto: 14 conversazioni non aperte", testo)
            # il tetto vale per la spesa complessiva: ripetere il comando non apre altre conversazioni
            codice, testo = self._principale(*comune, "--etichetta", "tetto", "--tetto-dollari", "0.0000001")
            self.assertEqual(codice, 3, testo)
            self.assertEqual(len(pilota.leggi_righe(os.path.join(self.cartella, "pilota_anthropic_tetto.jsonl"))), 1)

    def test_mostra_le_istruzioni_senza_eseguire(self):
        codice, testo = self._principale("--mostra", "proposta")
        self.assertEqual(codice, 0)
        for atteso in ("Discesa nei dati", '"name": "risolvi"', '"strict": true', "Impronta"):
            self.assertIn(atteso, testo)

    def test_un_errore_del_servizio_interrompe_con_un_messaggio(self):
        class Rotto(pilota.Simulato):
            def __init__(self, sforzo=None):
                super().__init__()

            def crea(self, *a, **k):
                raise RuntimeError("credenziali non trovate")
        with mock.patch.dict(pilota.FORNITORI, {"anthropic": Rotto}):
            codice, testo = self._principale("--fornitore", "anthropic", "--modelli", "claude-haiku-5-5",
                                             "--per-categoria", "1", "--etichetta", "rotto", "--conferma")
        self.assertEqual(codice, 2)
        self.assertIn("Esecuzione interrotta: RuntimeError: credenziali non trovate", testo)


class TestEsamina(unittest.TestCase):
    def test_motivi_e_stampa(self):
        percorso = os.path.join(_TMP.name, "esamina.jsonl")
        e = pilota.esegui(P, pilota.Simulato(), ["simulato"], ["solo_testo", "proposta"],
                          mod_domande.campione(P["domande"], 4), percorso=percorso)
        self.assertEqual(len(e["righe"]), 2 * 4 * 15)
        motivi = collections.Counter(esamina.motivo(x) for x in e["righe"])
        self.assertGreater(motivi["corretta"], 60)
        self.assertGreater(motivi["senza la fonte necessaria: il modello non ha risposto"], 0)
        self.assertGreater(motivi["valore preso dal testo quando occorreva il database"], 0)
        for riga in e["righe"]:
            self.assertIn(riga["id"], esamina.descrivi(riga))
        uscita = io.StringIO()
        with contextlib.redirect_stdout(uscita):
            self.assertEqual(esamina.principale([percorso, "--configurazione", "solo_testo"]), 0)
        non_corrette = sum(1 for x in e["righe"] if x["configurazione"] == "solo_testo" and not x["giudizio"]["corretta"])
        self.assertIn("Conversazioni mostrate: %d su 120" % non_corrette, uscita.getvalue())
        self.assertNotIn("CORRETTA\n", uscita.getvalue().replace("NON CORRETTA", ""))
        # una risposta inventata a una domanda senza fonte ha un motivo suo
        d, a = _domanda("M")
        inventata = {"id": d["id"], "configurazione": "proposta", "modello": "prova", "domanda": d["testo"], "atteso": a,
                     "stato": "ok", "chiamate": [], "risposta": _risposta(risposta="Sono 42.", valore=42),
                     "giudizio": pilota.valuta(d, a, _conv(_risposta(risposta="Sono 42.", valore=42)), P)}
        self.assertIn("nessuna fonte", esamina.motivo(inventata))


@unittest.skipIf(anthropic is None, "pacchetto anthropic non installato")
class TestSdk(unittest.TestCase):
    """Il percorso reale, con l'SDK ufficiale, senza rete: un trasporto finto risponde al posto del servizio."""

    FINALE = dict(_risposta(risposta="Entro 30 giorni.", fonte="testo", pagine=["politica-di-reso"]))

    def _fornitore(self, gestore):
        client = anthropic.Anthropic(api_key="non-usata", max_retries=0,
                                     http_client=httpx.Client(transport=httpx.MockTransport(gestore)))
        return pilota.Anthropic("medium", client=client)

    @staticmethod
    def _messaggio(contenuto, stop="tool_use", scritti=0, letti=3000):
        return httpx.Response(200, json={
            "id": "msg_prova", "type": "message", "role": "assistant", "model": "claude-haiku-5-5",
            "content": contenuto, "stop_reason": stop, "stop_sequence": None,
            "usage": {"input_tokens": 120, "output_tokens": 30, "cache_creation_input_tokens": scritti,
                      "cache_read_input_tokens": letti}})

    @staticmethod
    def _errore(stato, tipo, intestazioni=None):
        return httpx.Response(stato, headers=intestazioni or {},
                              json={"type": "error", "error": {"type": tipo, "message": "prova"}})

    def test_richiesta_ciclo_e_token(self):
        richieste = []

        def gestore(request):
            richieste.append(json.loads(request.content))
            if len(richieste) == 1:
                return self._messaggio([{"type": "thinking", "thinking": "", "signature": "firma"},
                                        {"type": "text", "text": "Leggo la pagina."},
                                        {"type": "tool_use", "id": "toolu_1", "name": "leggi_pagina",
                                         "input": {"pagina": "politica-di-reso", "parte": "completa"}}],
                                       scritti=3000, letti=0)
            return self._messaggio([{"type": "tool_use", "id": "toolu_2", "name": "rispondi", "input": self.FINALE}])

        d = next(x for x in P["domande"] if x["richiesta"]["pagina"] == "politica-di-reso")
        banco = pilota.Banco(P, "proposta")
        testo_sistema, strumenti_api = pilota.sistema("proposta", P), pilota.definizioni("proposta", banco.schema)
        c = pilota.conversazione(self._fornitore(gestore), "claude-haiku-5-5", testo_sistema, strumenti_api, banco, d,
                                 P["oggi"])
        self.assertEqual((c["stato"], c["turni"], c["risposta"]), ("ok", 2, self.FINALE))
        self.assertEqual(c["modello_risposta"], "claude-haiku-5-5")
        self.assertEqual(c["uso"], {"ingresso": 240, "uscita": 60, "cache_scritti": 3000, "cache_letti": 3000})
        self.assertEqual(c["testi"], ["Leggo la pagina."])
        prima, seconda = richieste
        self.assertEqual(sorted(prima), ["max_tokens", "messages", "model", "output_config", "system", "tools"])
        self.assertEqual((prima["model"], prima["max_tokens"], prima["output_config"]),
                         ("claude-haiku-5-5", pilota.MAX_TOKEN, {"effort": "medium"}))
        self.assertEqual(prima["system"], [{"type": "text", "text": testo_sistema,
                                            "cache_control": {"type": "ephemeral"}}])
        self.assertEqual(prima["tools"], strumenti_api)
        self.assertEqual(prima["messages"], [{"role": "user", "content": d["testo"]}])
        # il passo del modello torna indietro invariato, ragionamento compreso, seguito dal risultato dello strumento
        self.assertEqual([m["role"] for m in seconda["messages"]], ["user", "assistant", "user"])
        self.assertEqual([b["type"] for b in seconda["messages"][1]["content"]], ["thinking", "text", "tool_use"])
        self.assertEqual(seconda["messages"][1]["content"][0]["signature"], "firma")
        risultato = seconda["messages"][2]["content"][0]
        self.assertEqual((risultato["type"], risultato["tool_use_id"], risultato["is_error"]),
                         ("tool_result", "toolu_1", False))
        self.assertIn("# Politica di reso", risultato["content"])
        self.assertTrue(pilota.valuta(d, _atteso(d), c, P)["corretta"])

    def test_senza_credenziali_non_parte_nulla(self):
        ambiente = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
        cartella = os.path.join(_TMP.name, "risultati", "ecommerce")
        with mock.patch.dict(os.environ, ambiente, clear=True):
            self.assertIn("ANTHROPIC_API_KEY", pilota.Anthropic.manca())
            for conferma, codice_atteso in (((), 0), (("--conferma",), 2)):
                uscita = io.StringIO()
                with contextlib.redirect_stdout(uscita):
                    codice = pilota.principale(["--fornitore", "anthropic", "--modelli", "claude-haiku-5-5",
                                                "--per-categoria", "1", "--etichetta", "senza"] + list(conferma),
                                               radice=_TMP.name)
                self.assertEqual(codice, codice_atteso)
                self.assertIn("Nessuna chiamata eseguita", uscita.getvalue())
                self.assertIn("credenziali non trovate", uscita.getvalue())
                self.assertFalse(os.path.exists(os.path.join(cartella, "pilota_anthropic_senza.jsonl")))
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "non-usata"}):
            self.assertIsNone(pilota.Anthropic.manca())

    def test_rifiuto_del_modello(self):
        c = _conversa(self._fornitore(lambda request: self._messaggio([], stop="refusal")))
        self.assertEqual((c["stato"], c["turni"]), ("rifiuto", 1))

    def test_credenziali_rifiutate_non_si_riprova(self):
        chiamate = []

        def gestore(request):
            chiamate.append(1)
            return self._errore(401, "authentication_error")
        with self.assertRaises(anthropic.AuthenticationError):
            _conversa(self._fornitore(gestore))
        self.assertEqual(len(chiamate), 1)

    def test_limite_di_frequenza_si_riprova(self):
        chiamate = []

        def gestore(request):
            chiamate.append(1)
            if len(chiamate) == 1:
                return self._errore(429, "rate_limit_error", {"retry-after": "0"})
            return self._messaggio([{"type": "tool_use", "id": "toolu_1", "name": "rispondi", "input": self.FINALE}])
        self.assertEqual(_conversa(self._fornitore(gestore))["stato"], "ok")
        self.assertEqual(len(chiamate), 2)

    def test_servizio_non_disponibile_quattro_tentativi(self):
        chiamate = []

        def gestore(request):
            chiamate.append(1)
            return self._errore(529, "overloaded_error")
        with mock.patch.object(pilota.time, "sleep") as attesa:
            with self.assertRaises(anthropic.APIStatusError):
                _conversa(self._fornitore(gestore))
        self.assertEqual((len(chiamate), attesa.call_count), (4, 4))


if __name__ == "__main__":
    unittest.main()

"""Pagine con sezione dati del caso e-commerce: contratti di discesa, query verificate e prosa.

Sette pagine: vendite, sconti, resi, clienti, spedizioni, scorte e acquisti dai fornitori. Le prime cinque
riportano un valore per mese e per mercato; le ultime due, che non hanno un mercato, un valore per mese.

Le query verificate sono scritte a mano e non ricalcano l'espressione della misura dichiarata nel
contratto: il lint confronta i due risultati. La prosa afferma soltanto cio' che i dati mostrano: ogni
affermazione verificabile ha il suo controllo in `TestCoerenzaTraTestoEDati`.
"""
from .. import config as C
from .. import pagine as mod_pagine
from ..semantica import ETICHETTA_TOTALE
from . import dati

SCHEMA_FRONTMATTER = {
    "titolo": "Schema della wiki",
    "tipo": "schema",
    "gerarchie": {"tempo": ["giorno", "mese", "trimestre", "anno"],
                  "luogo": ["paese", "mercato", "tutti_i_mercati"],
                  "prodotto": ["variante", "prodotto", "categoria", "tutti_i_prodotti"]},
    "livelli": {"paese": "shopify_market_regions.country_name", "mercato": "shopify_markets.name",
                "variante": "shopify_variants.sku", "prodotto": "shopify_products.title",
                "categoria": "shopify_products.product_type"},
    # l'ordine conta: il luogo di un ordine e' il paese di spedizione, non quello del cliente
    "relazioni": [
        {"da": "shopify_market_regions.market_id", "a": "shopify_markets.id"},
        {"da": "shopify_orders.shipping_country_code", "a": "shopify_market_regions.country_code"},
        {"da": "shopify_orders.customer_id", "a": "shopify_customers.id"},
        {"da": "shopify_orders.discount_code", "a": "shopify_discount_codes.code"},
        {"da": "shopify_customers.country_code", "a": "shopify_market_regions.country_code"},
        {"da": "shopify_order_lines.order_id", "a": "shopify_orders.id"},
        {"da": "shopify_order_lines.product_id", "a": "shopify_products.id"},
        {"da": "shopify_order_lines.variant_id", "a": "shopify_variants.id"},
        {"da": "shopify_variants.product_id", "a": "shopify_products.id"},
        {"da": "shopify_fulfillments.order_id", "a": "shopify_orders.id"},
        {"da": "shopify_refunds.order_id", "a": "shopify_orders.id"},
        {"da": "shopify_refund_lines.refund_id", "a": "shopify_refunds.id"},
        {"da": "shopify_refund_lines.order_line_id", "a": "shopify_order_lines.id"},
        {"da": "wms_ordini_fornitore.fornitore_id", "a": "wms_fornitori.id"},
        {"da": "wms_ordini_fornitore.sku", "a": "shopify_variants.sku"},
        {"da": "wms_giacenze.sku", "a": "shopify_variants.sku"},
    ],
    "registro_caricamenti": {"tabella": "caricamenti", "identificativo": "id", "data": "eseguito_il"},
}

SCHEMA = """# Schema della wiki

Questo file stabilisce le convenzioni che l'agente segue quando mantiene la wiki e quando risponde alle domande. Le fonti grezze stanno nella cartella `fonti/` e non vengono mai modificate.

## Tipi di pagina

- `pagina_testuale`: regole, procedure e definizioni.
- `pagina_con_dati`: argomenti che hanno una controparte nel database. Il frontmatter contiene il contratto di discesa; la sezione «Dati di sintesi» contiene le viste del testo.

## Il database

Il database dei report è caricato ogni notte da due fonti. Le tabelle `shopify_*` riportano gli oggetti di Shopify con i nomi dei campi originali: mercati e paesi, prodotti e varianti, clienti, ordini e righe d'ordine, spedizioni, rimborsi, codici sconto. Le tabelle `wms_*` vengono dal gestionale di magazzino: fornitori, ordini ai fornitori e giacenze di fine mese. Le date sono riportate senza l'ora, nel fuso del negozio. A ogni riga il caricamento aggiunge `registrato_il`, la data in cui la riga è entrata nel database, e `aggiornato_il`; le modifiche successive sono annotate in `registro_modifiche`.

## Regole per le pagine con dati

1. I valori numerici compaiono soltanto nelle tabelle della sezione «Dati di sintesi». Le tabelle sono prodotte eseguendo le query verificate della cartella `query/` e non vanno mai scritte o corrette a mano.
2. La prosa interpreta i valori e ne spiega le cause, senza riportare numeri che non siano nelle tabelle.
3. Ogni vista del testo dichiara misura, livelli, periodo e data di compilazione.
4. Un rapporto non si memorizza: si dichiarano numeratore e denominatore e lo si ricava dai componenti.

## Gerarchie, livelli e relazioni

Le gerarchie dei livelli, la colonna che identifica i membri di ciascun livello e le relazioni tra le tabelle sono dichiarate nel frontmatter di questo file e valgono per tutti i contratti. Il tempo si articola in giorno, mese, trimestre e anno; il luogo in paese e mercato; il prodotto in variante, prodotto e categoria.

Il luogo di un ordine è il paese a cui viene spedito. Ogni paese appartiene a un solo mercato, ogni variante a un solo prodotto e ogni prodotto a una sola categoria: il valore di un livello è la somma dei valori dei suoi membri. Giacenze e ordini ai fornitori non hanno un mercato: le loro tabelle riportano un solo valore per mese.

## Come rispondere alle domande

Per le domande che riguardano una pagina con dati si segue la skill `discesa-nei-dati`.
"""

_MERCATO = ("JOIN shopify_market_regions r ON r.country_code = o.shipping_country_code\n"
            "JOIN shopify_markets m ON m.id = r.market_id\n")


def _per_mercato(commento, espressione, alias, da, dove, tempo="o.created_at"):
    return ("-- %s\nSELECT strftime('%%Y-%%m', %s) AS mese, m.name AS mercato, %s AS %s\n%s\n%s"
            "WHERE %s BETWEEN :dal AND :al%s\nGROUP BY mese, mercato"
            % (commento, tempo, espressione, alias, da, _MERCATO, tempo, " AND " + dove if dove else ""))


def _per_mese(commento, espressione, alias, tabella, tempo):
    return ("-- %s\nSELECT strftime('%%Y-%%m', %s) AS mese, '%s' AS luogo, %s AS %s\nFROM %s\n"
            "WHERE %s BETWEEN :dal AND :al\nGROUP BY mese" % (commento, tempo, ETICHETTA_TOTALE, espressione, alias,
                                                              tabella, tempo))


_VALIDO = "o.cancelled_at IS NULL"
_RIGHE = "FROM shopify_order_lines l\nJOIN shopify_orders o ON o.id = l.order_id"
_SPEDIZIONI = "FROM shopify_fulfillments f\nJOIN shopify_orders o ON o.id = f.order_id"
_RIMBORSI = "FROM shopify_refunds rf\nJOIN shopify_orders o ON o.id = rf.order_id"

QUERY_VERIFICATE = {
    "numero_ordini": _per_mercato("Ordini non annullati per mese dell'ordine e mercato di spedizione",
                                  "COUNT(*)", "numero_ordini", "FROM shopify_orders o", _VALIDO),
    "fatturato": _per_mercato("Prezzo dei prodotti al netto degli sconti, negli ordini non annullati",
                              "ROUND(SUM(l.price * l.quantity - l.total_discount), 2)", "fatturato", _RIGHE, _VALIDO),
    "pezzi_venduti": _per_mercato("Pezzi delle righe degli ordini non annullati", "SUM(l.quantity)",
                                  "pezzi_venduti", _RIGHE, _VALIDO),
    "fatturato_netto": _per_mercato("Fatturato al netto dei rimborsi, per mese dell'ordine",
                                    "ROUND(SUM(o.current_subtotal_price), 2)", "fatturato_netto",
                                    "FROM shopify_orders o", None),
    "ordini_con_sconto": _per_mercato("Ordini non annullati con uno sconto", "COUNT(*)", "ordini_con_sconto",
                                      "FROM shopify_orders o", _VALIDO + " AND o.total_discounts > 0"),
    "importo_sconti": _per_mercato("Sconti applicati agli ordini non annullati", "ROUND(SUM(o.total_discounts), 2)",
                                   "importo_sconti", "FROM shopify_orders o", _VALIDO),
    "numero_rimborsi": _per_mercato("Rimborsi per mese del rimborso e mercato dell'ordine", "COUNT(*)",
                                    "numero_rimborsi", _RIMBORSI, None, "rf.created_at"),
    "importo_rimborsato": _per_mercato("Importo rimborsato per mese del rimborso", "ROUND(SUM(rf.amount), 2)",
                                       "importo_rimborsato", _RIMBORSI, None, "rf.created_at"),
    "ordini_con_rimborso": _per_mercato("Ordini del mese per i quali e' stato emesso un rimborso", "COUNT(*)",
                                        "ordini_con_rimborso", "FROM shopify_orders o",
                                        "o.financial_status IN ('refunded', 'partially_refunded')"),
    "nuovi_clienti": ("-- Clienti per mese di creazione e mercato del paese\n"
                      "SELECT strftime('%Y-%m', c.created_at) AS mese, m.name AS mercato, COUNT(*) AS nuovi_clienti\n"
                      "FROM shopify_customers c\nJOIN shopify_market_regions r ON r.country_code = c.country_code\n"
                      "JOIN shopify_markets m ON m.id = r.market_id\n"
                      "WHERE c.created_at BETWEEN :dal AND :al\nGROUP BY mese, mercato"),
    "ordini_di_riacquisto": _per_mercato("Ordini non annullati di clienti che avevano gia' fatto almeno un ordine, "
                                         "anche se poi annullato", "COUNT(*)",
                                         "ordini_di_riacquisto", "FROM shopify_orders o",
                                         _VALIDO + " AND o.customer_order_index > 1"),
    "spedizioni": _per_mercato("Spedizioni per mese di partenza e mercato di destinazione", "COUNT(*)", "spedizioni",
                               _SPEDIZIONI, None, "f.created_at"),
    "consegne_effettuate": _per_mercato("Spedizioni del mese gia' consegnate", "COUNT(f.delivered_at)",
                                        "consegne_effettuate", _SPEDIZIONI, None, "f.created_at"),
    "consegne_in_ritardo": _per_mercato("Spedizioni del mese consegnate dopo la data stimata", "COUNT(*)",
                                        "consegne_in_ritardo", _SPEDIZIONI,
                                        "f.delivered_at > f.estimated_delivery_at", "f.created_at"),
    "giorni_di_consegna": _per_mercato("Giorni complessivi tra partenza e consegna delle spedizioni consegnate",
                                       "CAST(TOTAL(julianday(f.delivered_at) - julianday(f.created_at)) AS INTEGER)",
                                       "giorni_di_consegna", _SPEDIZIONI, None, "f.created_at"),
    "pezzi_in_giacenza": _per_mese("Pezzi disponibili alla rilevazione di fine mese", "SUM(quantita)",
                                   "pezzi_in_giacenza", "wms_giacenze", "data_rilevazione"),
    "valore_giacenza": _per_mese("Valore al costo dei pezzi disponibili alla rilevazione di fine mese",
                                 "ROUND(SUM(valore), 2)", "valore_giacenza", "wms_giacenze", "data_rilevazione"),
    "pezzi_ordinati": _per_mese("Pezzi ordinati ai fornitori per mese dell'ordine", "SUM(quantita)", "pezzi_ordinati",
                                "wms_ordini_fornitore", "data_ordine"),
    "importo_ordini_fornitore": _per_mese("Importo degli ordini ai fornitori per mese dell'ordine",
                                          "ROUND(SUM(importo), 2)", "importo_ordini_fornitore",
                                          "wms_ordini_fornitore", "data_ordine"),
    "numero_ordini_fornitore": _per_mese("Ordini ai fornitori per mese dell'ordine", "COUNT(*)",
                                         "numero_ordini_fornitore", "wms_ordini_fornitore", "data_ordine"),
}
SENZA_MERCATO = ("pezzi_in_giacenza", "valore_giacenza", "pezzi_ordinati", "importo_ordini_fornitore",
                 "numero_ordini_fornitore")


def file_query(misura):
    return "%s_%s.sql" % (misura, "per_mese" if misura in SENZA_MERCATO else "per_mese_e_mercato")


# ----------------------------------------------------------------- contratti
_ORDINI = {"tempo": "shopify_orders.created_at", "inserimento": "shopify_orders.registrato_il",
           "modifica": "shopify_orders.aggiornato_il"}
_LUOGO = ["shopify_orders.shipping_country_code", "shopify_market_regions.market_id"]
_BASE_ORDINI = ["shopify_orders.created_at"] + _LUOGO
_NON_ANNULLATO = "shopify_orders.cancelled_at IS NULL"
_RIGA_VALIDA = "shopify_order_lines.order_id NOT IN (SELECT id FROM shopify_orders WHERE cancelled_at IS NOT NULL)"


def _flusso(tabella, tempo, espressione, dipende_da, tipo="flusso"):
    return {"tipo": tipo, "tabella": tabella, "espressione": espressione, "tempo": tempo, "dipende_da": dipende_da}


def _somma_se(condizione, valore="1"):
    return "COALESCE(SUM(CASE WHEN %s THEN %s ELSE 0 END), 0)" % (condizione, valore)


NUMERO_ORDINI = _flusso("shopify_orders", "shopify_orders.created_at", _somma_se(_NON_ANNULLATO),
                        _BASE_ORDINI + ["shopify_orders.cancelled_at"])


def _viste(tc, nomi, luogo):
    return [{"misura": n, "livelli": {"tempo": "mese", "luogo": luogo},
             "periodo": {"dal": C.VISTE_DAL, "al": C.VISTE_AL}, "compilata_il": tc, "query": file_query(n)}
            for n in nomi]


# Descrizione a parole di ogni misura, riportata nel contratto accanto alla definizione: serve a chi deve
# scegliere la misura giusta per una domanda. Riprende le definizioni del glossario.
DESCRIZIONI = {
    "numero_ordini": "Ordini non annullati, per giorno di creazione e paese di spedizione",
    "fatturato": "Prezzo dei prodotti ordinati al netto degli sconti, negli ordini non annullati; IVA compresa, "
                 "spedizione esclusa, rimborsi non sottratti",
    "pezzi_venduti": "Pezzi delle righe degli ordini non annullati",
    "fatturato_netto": "Fatturato al netto dei rimborsi, cioè il fatturato degli ordini del periodo dopo aver tolto "
                       "il valore degli articoli rimborsati; attribuito al periodo dell'ordine",
    "valore_medio_ordine": "Valore medio dell'ordine, cioè il fatturato diviso per il numero di ordini",
    "pezzi_per_ordine": "Pezzi venduti divisi per il numero di ordini",
    "ordini_con_sconto": "Ordini non annullati a cui è stato applicato un codice sconto",
    "importo_sconti": "Somma degli sconti applicati agli ordini non annullati",
    "quota_ordini_con_sconto": "Ordini con sconto divisi per il numero di ordini",
    "numero_rimborsi": "Rimborsi emessi, per giorno di emissione e paese dell'ordine; compresi quelli per i pacchi "
                       "smarriti",
    "importo_rimborsato": "Importo restituito ai clienti con i rimborsi emessi, per giorno di emissione",
    "ordini_con_rimborso": "Ordini per i quali è stato emesso un rimborso, per giorno dell'ordine",
    "tasso_di_reso": "Tasso di reso, cioè gli ordini con rimborso divisi per gli ordini dello stesso periodo",
    "rimborso_medio": "Importo rimborsato diviso per il numero di rimborsi",
    "nuovi_clienti": "Clienti creati nel periodo, cioè al primo ordine, per paese del cliente",
    "ordini_di_riacquisto": "Ordini non annullati di clienti che avevano già fatto almeno un ordine, anche se poi "
                            "annullato",
    "quota_riacquisto": "Ordini di riacquisto divisi per il numero di ordini",
    "spedizioni": "Spedizioni partite dal magazzino, per giorno di partenza e paese di destinazione",
    "consegne_effettuate": "Spedizioni partite nel periodo che risultano consegnate",
    "consegne_in_ritardo": "Spedizioni partite nel periodo e consegnate dopo la data stimata",
    "giorni_di_consegna": "Giorni tra partenza e consegna, sommati sulle spedizioni consegnate; serve al tempo medio",
    "tasso_di_ritardo": "Consegne in ritardo divise per le consegne effettuate",
    "tempo_medio_di_consegna": "Giorni di consegna divisi per le consegne effettuate",
    "pezzi_in_giacenza": "Pezzi disponibili in magazzino alla rilevazione di fine mese",
    "valore_giacenza": "Valore al costo standard dei pezzi disponibili alla rilevazione di fine mese",
    "pezzi_ordinati": "Pezzi ordinati ai fornitori, per data dell'ordine",
    "importo_ordini_fornitore": "Importo degli ordini ai fornitori al netto delle note di credito, per data dell'ordine",
    "numero_ordini_fornitore": "Ordini emessi verso i fornitori, per data dell'ordine",
    "costo_medio_per_pezzo": "Importo degli ordini ai fornitori diviso per i pezzi ordinati",
}


def _contratto(tc, tabelle, consolidamento, grana, misure, viste, predefinito, non_usare, usare, luogo="mercato"):
    misure = {nome: dict([("tipo", m["tipo"]), ("descrizione", DESCRIZIONI[nome])] +
                         [(k, v) for k, v in m.items() if k != "tipo"]) for nome, m in misure.items()}
    parametro = {"nome": "periodo"}
    if predefinito:
        parametro["predefinito"] = "ultimo_mese_chiuso"
    return {
        "versione": 2,
        "tabelle": tabelle,
        "registro_modifiche": "registro_modifiche",
        "grana": grana,
        "copertura": {"dal": C.DATA_INIZIO.isoformat(), "aggiornamento": "giornaliero"},
        "consolidamento_giorni": consolidamento,
        "misure": misure,
        "parametri_richiesti": [parametro],
        "viste_testo": _viste(tc, viste, luogo),
        "non_usare_quando": non_usare,
        "usare_quando": usare,
        "query_verificate": [file_query(n) for n in viste],
    }


def contratto_vendite(tc):
    righe = ["shopify_order_lines.created_at", "shopify_order_lines.order_id", "shopify_orders.cancelled_at"] + _LUOGO
    return _contratto(
        tc, {"shopify_orders": _ORDINI,
             "shopify_order_lines": {"tempo": "shopify_order_lines.created_at",
                                     "inserimento": "shopify_order_lines.registrato_il"}},
        dati.CONSOLIDAMENTO["ordini"], {"tempo": "giorno", "luogo": "paese", "prodotto": "variante"},
        {"numero_ordini": NUMERO_ORDINI,
         "fatturato": _flusso("shopify_order_lines", "shopify_order_lines.created_at",
                              "ROUND(%s, 2)" % _somma_se(_RIGA_VALIDA, "shopify_order_lines.price * "
                                                         "shopify_order_lines.quantity - shopify_order_lines.total_discount"),
                              righe + ["shopify_order_lines.price", "shopify_order_lines.quantity",
                                       "shopify_order_lines.total_discount"]),
         "pezzi_venduti": _flusso("shopify_order_lines", "shopify_order_lines.created_at",
                                  _somma_se(_RIGA_VALIDA, "shopify_order_lines.quantity"),
                                  righe + ["shopify_order_lines.quantity"]),
         "fatturato_netto": _flusso("shopify_orders", "shopify_orders.created_at",
                                    "ROUND(COALESCE(SUM(shopify_orders.current_subtotal_price), 0), 2)",
                                    _BASE_ORDINI + ["shopify_orders.current_subtotal_price"]),
         "valore_medio_ordine": {"tipo": "rapporto", "numeratore": "fatturato", "denominatore": "numero_ordini"},
         "pezzi_per_ordine": {"tipo": "rapporto", "numeratore": "pezzi_venduti", "denominatore": "numero_ordini"}},
        ["numero_ordini", "fatturato", "pezzi_venduti", "fatturato_netto"], True,
        ["definizione di fatturato", "calendario delle promozioni", "ragioni della stagionalità delle vendite"],
        ["prodotti più venduti", "ordini sopra un importo", "ordini per metodo di pagamento", "elenchi di ordini"])


def contratto_sconti(tc):
    valido_e_scontato = _NON_ANNULLATO + " AND shopify_orders.total_discounts > 0"
    dipende = _BASE_ORDINI + ["shopify_orders.cancelled_at", "shopify_orders.total_discounts"]
    return _contratto(
        tc, {"shopify_orders": _ORDINI}, dati.CONSOLIDAMENTO["ordini"],
        {"tempo": "giorno", "luogo": "paese", "prodotto": "tutti_i_prodotti"},
        {"numero_ordini": NUMERO_ORDINI,
         "ordini_con_sconto": _flusso("shopify_orders", "shopify_orders.created_at", _somma_se(valido_e_scontato),
                                      dipende),
         "importo_sconti": _flusso("shopify_orders", "shopify_orders.created_at",
                                   "ROUND(%s, 2)" % _somma_se(_NON_ANNULLATO, "shopify_orders.total_discounts"), dipende),
         "quota_ordini_con_sconto": {"tipo": "rapporto", "numeratore": "ordini_con_sconto",
                                     "denominatore": "numero_ordini"}},
        ["ordini_con_sconto", "importo_sconti", "numero_ordini"], False,
        ["regole dei codici sconto", "date delle campagne", "chi può creare un codice"],
        ["ordini per codice sconto", "sconto medio di un codice", "elenchi di ordini scontati"])


def contratto_resi(tc):
    rimborsi = ["shopify_refunds.created_at", "shopify_refunds.order_id"] + _LUOGO
    con_rimborso = "shopify_orders.financial_status IN ('refunded', 'partially_refunded')"
    return _contratto(
        tc, {"shopify_refunds": {"tempo": "shopify_refunds.created_at", "inserimento": "shopify_refunds.registrato_il"},
             "shopify_orders": _ORDINI,
             "shopify_refund_lines": {"tempo": "shopify_refund_lines.created_at",
                                      "inserimento": "shopify_refund_lines.registrato_il"}},
        dati.CONSOLIDAMENTO["ordini"], {"tempo": "giorno", "luogo": "paese", "prodotto": "tutti_i_prodotti"},
        {"numero_rimborsi": _flusso("shopify_refunds", "shopify_refunds.created_at", "COUNT(*)", rimborsi),
         "importo_rimborsato": _flusso("shopify_refunds", "shopify_refunds.created_at",
                                       "ROUND(COALESCE(SUM(shopify_refunds.amount), 0), 2)",
                                       rimborsi + ["shopify_refunds.amount"]),
         "ordini_con_rimborso": _flusso("shopify_orders", "shopify_orders.created_at", _somma_se(con_rimborso),
                                        _BASE_ORDINI + ["shopify_orders.financial_status"]),
         "numero_ordini": NUMERO_ORDINI,
         "tasso_di_reso": {"tipo": "rapporto", "numeratore": "ordini_con_rimborso", "denominatore": "numero_ordini"},
         "rimborso_medio": {"tipo": "rapporto", "numeratore": "importo_rimborsato", "denominatore": "numero_rimborsi"}},
        ["numero_rimborsi", "importo_rimborsato", "ordini_con_rimborso", "numero_ordini"], False,
        ["regole e costi del reso", "tempi del rimborso", "cause note di un aumento dei resi"],
        ["resi per motivo", "resi per prodotto o per taglia", "merce rientrata in magazzino", "elenchi di rimborsi"])


def contratto_clienti(tc):
    clienti = ["shopify_customers.created_at", "shopify_customers.country_code", "shopify_market_regions.market_id"]
    return _contratto(
        tc, {"shopify_customers": {"tempo": "shopify_customers.created_at",
                                   "inserimento": "shopify_customers.registrato_il"},
             "shopify_orders": _ORDINI},
        dati.CONSOLIDAMENTO["ordini"], {"tempo": "giorno", "luogo": "paese", "prodotto": "tutti_i_prodotti"},
        {"nuovi_clienti": _flusso("shopify_customers", "shopify_customers.created_at", "COUNT(*)", clienti),
         "ordini_di_riacquisto": _flusso("shopify_orders", "shopify_orders.created_at",
                                         _somma_se(_NON_ANNULLATO + " AND shopify_orders.customer_order_index > 1"),
                                         _BASE_ORDINI + ["shopify_orders.cancelled_at",
                                                         "shopify_orders.customer_order_index"]),
         "numero_ordini": NUMERO_ORDINI,
         "quota_riacquisto": {"tipo": "rapporto", "numeratore": "ordini_di_riacquisto",
                              "denominatore": "numero_ordini"}},
        ["nuovi_clienti", "ordini_di_riacquisto", "numero_ordini"], True,
        ["regole sulla privacy", "iscrizione alla newsletter", "definizione di cliente nuovo"],
        ["clienti iscritti alla newsletter", "clienti con più ordini", "elenchi di clienti"])


def contratto_spedizioni(tc):
    base = ["shopify_fulfillments.created_at", "shopify_fulfillments.order_id"] + _LUOGO
    consegna = base + ["shopify_fulfillments.delivered_at"]
    f = "shopify_fulfillments"
    return _contratto(
        tc, {f: {"tempo": f + ".created_at", "inserimento": f + ".registrato_il", "modifica": f + ".aggiornato_il"},
             "shopify_orders": _ORDINI},
        dati.CONSOLIDAMENTO["spedizioni"], {"tempo": "giorno", "luogo": "paese", "prodotto": "tutti_i_prodotti"},
        {"spedizioni": _flusso(f, f + ".created_at", "COUNT(*)", base),
         "consegne_effettuate": _flusso(f, f + ".created_at", "COUNT(%s.delivered_at)" % f, consegna),
         "consegne_in_ritardo": _flusso(f, f + ".created_at",
                                        _somma_se("%s.delivered_at > %s.estimated_delivery_at" % (f, f)),
                                        consegna + [f + ".estimated_delivery_at"]),
         "giorni_di_consegna": _flusso(f, f + ".created_at",
                                       "COALESCE(SUM(CAST(julianday(%s.delivered_at) - julianday(%s.created_at) "
                                       "AS INTEGER)), 0)" % (f, f), consegna),
         "tasso_di_ritardo": {"tipo": "rapporto", "numeratore": "consegne_in_ritardo",
                              "denominatore": "consegne_effettuate"},
         "tempo_medio_di_consegna": {"tipo": "rapporto", "numeratore": "giorni_di_consegna",
                                     "denominatore": "consegne_effettuate"}},
        ["spedizioni", "consegne_effettuate", "consegne_in_ritardo", "giorni_di_consegna"], False,
        ["tempi di consegna previsti", "corrieri usati in un mercato", "cause note di un aumento dei ritardi"],
        ["consegne per corriere", "spedizioni con molti giorni di ritardo", "elenchi di spedizioni"])


def contratto_scorte(tc):
    def stock(colonna, espressione):
        return _flusso("wms_giacenze", "wms_giacenze.data_rilevazione", espressione,
                       ["wms_giacenze.%s" % colonna, "wms_giacenze.data_rilevazione", "wms_giacenze.sku"], "stock")
    return _contratto(
        tc, {"wms_giacenze": {"tempo": "wms_giacenze.data_rilevazione", "inserimento": "wms_giacenze.registrato_il",
                              "modifica": "wms_giacenze.aggiornato_il"}},
        dati.CONSOLIDAMENTO["giacenze"], {"tempo": "mese", "luogo": "tutti_i_mercati", "prodotto": "variante"},
        # senza COALESCE: dove manca la rilevazione lo stock non vale zero, non ha un valore
        {"pezzi_in_giacenza": stock("quantita", "SUM(wms_giacenze.quantita)"),
         "valore_giacenza": stock("valore", "ROUND(SUM(wms_giacenze.valore), 2)")},
        ["pezzi_in_giacenza", "valore_giacenza"], False,
        ["regole di riordino", "procedura di inventario", "che cosa succede quando un articolo è esaurito"],
        ["varianti esaurite", "articoli con la giacenza più alta o più bassa", "elenchi di giacenze"],
        luogo="tutti_i_mercati")


def contratto_acquisti(tc):
    t = "wms_ordini_fornitore"
    base = [t + ".data_ordine", t + ".sku"]
    return _contratto(
        tc, {t: {"tempo": t + ".data_ordine", "inserimento": t + ".registrato_il", "modifica": t + ".aggiornato_il"}},
        dati.CONSOLIDAMENTO["acquisti"], {"tempo": "giorno", "luogo": "tutti_i_mercati", "prodotto": "variante"},
        {"pezzi_ordinati": _flusso(t, t + ".data_ordine", "COALESCE(SUM(%s.quantita), 0)" % t, base + [t + ".quantita"]),
         "importo_ordini_fornitore": _flusso(t, t + ".data_ordine", "ROUND(COALESCE(SUM(%s.importo), 0), 2)" % t,
                                             base + [t + ".importo"]),
         "numero_ordini_fornitore": _flusso(t, t + ".data_ordine", "COUNT(*)", base),
         "costo_medio_per_pezzo": {"tipo": "rapporto", "numeratore": "importo_ordini_fornitore",
                                   "denominatore": "pezzi_ordinati"}},
        ["pezzi_ordinati", "importo_ordini_fornitore", "numero_ordini_fornitore"], True,
        ["tempi di consegna dei fornitori", "regole di riordino", "controllo di qualità"],
        ["ordini per fornitore", "ordini arrivati in ritardo", "merce non ancora arrivata", "elenchi di ordini"],
        luogo="tutti_i_mercati")


# --------------------------------------------------------------------- prosa
PROSA_VENDITE = """# Vendite online

Ordini, fatturato e pezzi venduti del negozio online, per mercato. Le definizioni sono in [[glossario-kpi]], i mercati in [[mercati-e-paesi]], le campagne in [[calendario-promozionale-2026]].

## Che cosa riporta la pagina

Le tabelle in fondo alla pagina riportano, per ciascun mese e per ciascun mercato, il numero di ordini, il fatturato, i pezzi venduti e il fatturato al netto dei rimborsi. Se ne ricavano il valore medio dell'ordine e i pezzi per ordine. Per un singolo paese, per un prodotto o una categoria, o per periodi diversi occorre interrogare i dati.

## Andamento e interpretazione

L'Italia è il mercato principale, con poco meno della metà degli ordini; segue il mercato DACH. Il valore medio dell'ordine è simile in tutti i mercati.

Gli ordini seguono il calendario delle promozioni. I mesi più forti sono novembre e dicembre, per il Black Friday e i regali di fine anno, e luglio, per i saldi estivi; i più deboli sono febbraio e agosto. Nella settimana del Black Friday gli ordini di ogni giorno sono più del doppio di quelli del resto di novembre.

Che cosa si vende cambia con la stagione: le T-shirt soprattutto tra aprile e agosto, felpe e giacche tra ottobre e gennaio. Il dettaglio per categoria non è riportato nelle tabelle.

## Avvertenze

Il fatturato al netto dei rimborsi di un mese diminuisce finché arrivano resi per gli ordini di quel mese: un rimborso arriva in media una ventina di giorni dopo l'ordine e può arrivare dopo due mesi. I valori degli ultimi mesi sono quindi provvisori. Un ordine annullato esce dal numero degli ordini, dal fatturato e dai pezzi venduti.
"""

PROSA_SCONTI = """# Sconti e promozioni

Uso dei codici sconto, per mercato. Le regole sono in [[codici-sconto]], le date delle campagne in [[calendario-promozionale-2026]].

## Che cosa riporta la pagina

Le tabelle in fondo alla pagina riportano, per ciascun mese e per ciascun mercato, il numero di ordini con uno sconto, l'importo degli sconti e il numero di ordini, da cui si ricava la quota di ordini scontati. Per un singolo codice o per un periodo diverso occorre interrogare i dati.

## Andamento e interpretazione

In un mese senza campagne circa un ordine su quattro usa un codice sconto. Nei mesi dei saldi, gennaio e luglio, gli ordini scontati sono più della metà; a novembre, con la settimana del Black Friday, sono intorno alla metà.

Il codice più usato è WELCOME10, riservato al primo ordine. I codici delle campagne vengono usati soltanto nei giorni della campagna.

## Avvertenze

Lo sconto di un ordine non cambia dopo l'acquisto. Gli ordini annullati non sono contati.
"""

PROSA_RESI = """# Resi e rimborsi

Rimborsi e tasso di reso, per mercato. Le regole sono in [[politica-di-reso]], le definizioni in [[glossario-kpi]].

## Che cosa riporta la pagina

Le tabelle in fondo alla pagina riportano due cose diverse. Il numero dei rimborsi e l'importo rimborsato sono attribuiti al mese in cui il rimborso è stato emesso. Gli ordini con rimborso sono invece attribuiti al mese dell'ordine: divisi per il numero di ordini dello stesso mese danno il tasso di reso. Per un prodotto, una taglia o un motivo di reso occorre interrogare i dati.

## Andamento e interpretazione

Il mercato DACH ha il tasso di reso più alto; Iberia e Italia hanno i più bassi. I pantaloni sono la categoria più resa, gli accessori la meno resa. Circa metà dei resi ha per motivo la taglia, troppo piccola o troppo grande.

Da settembre 2026 il tasso di reso del mercato DACH è salito in modo evidente: dal 1° settembre il reso è gratuito anche in quel mercato, come riportato in [[verbale-riunione-2026-10-14]].

Dei Jeans Darsena ordinati a settembre 2026 più della metà è stata resa: un lotto aveva la cerniera difettosa. Il difetto riguarda quel solo prodotto.

## Avvertenze

Il tasso di reso degli ultimi mesi è provvisorio: cresce finché arrivano i resi degli ordini di quei mesi. Tra i rimborsi sono compresi quelli per i pacchi smarriti dal corriere.
"""

PROSA_CLIENTI = """# Clienti e riacquisti

Nuovi clienti e ordini di chi ha già acquistato, per mercato. Le definizioni sono in [[glossario-kpi]], le regole sui dati personali in [[privacy-e-dati-dei-clienti]].

## Che cosa riporta la pagina

Le tabelle in fondo alla pagina riportano, per ciascun mese e per ciascun mercato, i nuovi clienti, gli ordini di riacquisto e il numero di ordini, da cui si ricava la quota di riacquisto. Un cliente è attribuito al mercato del paese del suo indirizzo. Per un singolo paese o per un periodo diverso occorre interrogare i dati.

## Andamento e interpretazione

Circa un ordine su tre viene da un cliente che aveva già acquistato; la quota è simile in tutti i mercati. È cresciuta nel tempo: nel 2024 era intorno a un ordine su sette.

I nuovi clienti seguono l'andamento degli ordini: sono di più nei mesi delle promozioni, novembre e luglio, e di meno a febbraio e ad agosto.

## Avvertenze

Un cliente viene creato con il suo primo ordine, anche se poi l'ordine viene annullato. Per questo è un ordine di riacquisto anche quello di un cliente il cui primo ordine era stato annullato.
"""

PROSA_SPEDIZIONI = """# Spedizioni e consegne

Spedizioni, consegne e ritardi, per mercato di destinazione. I corrieri e i tempi previsti sono in [[spedizioni-e-corrieri]].

## Che cosa riporta la pagina

Le tabelle in fondo alla pagina riportano, per ciascun mese di partenza e per ciascun mercato, le spedizioni, le consegne effettuate, le consegne in ritardo e i giorni complessivi di consegna. Se ne ricavano il tasso di ritardo e il tempo medio di consegna. Per un corriere, per un paese o per un periodo diverso occorre interrogare i dati.

## Andamento e interpretazione

L'Italia ha il tempo medio di consegna più breve e il tasso di ritardo più basso; il Nord Europa ha i tempi più lunghi. A dicembre i ritardi aumentano per il picco dei volumi.

A giugno 2026 il tasso di ritardo del mercato DACH è salito in modo evidente: dall'8 al 19 giugno uno sciopero ha fermato il centro di smistamento di AlpenLogistik a Monaco. Sono arrivate in ritardo soprattutto le spedizioni affidate ad AlpenLogistik in quei giorni e in quelli appena precedenti.

## Avvertenze

Le spedizioni sono attribuite al mese di partenza. Le spedizioni degli ultimi giorni del mese vengono consegnate nei giorni successivi, e una piccola parte delle conferme di consegna viene registrata con un ritardo che arriva a tre settimane: consegne e ritardi dell'ultimo mese possono quindi crescere dopo la compilazione della pagina.
"""

PROSA_SCORTE = """# Scorte di magazzino

Giacenze del magazzino a fine mese. Le regole di riordino sono in [[politica-di-riordino]], la rilevazione in [[magazzino-e-logistica]].

## Che cosa riporta la pagina

Le tabelle in fondo alla pagina riportano, per ciascuna rilevazione di fine mese, i pezzi in giacenza e il loro valore al costo. Sono misure di stock: il valore di un mese non si somma a quello di un altro mese. Il magazzino è uno solo e le giacenze non sono divise per mercato. Per una categoria, un prodotto o una variante occorre interrogare i dati.

## Andamento e interpretazione

Nei dodici mesi riportati le scorte sono più basse a fine novembre, dopo il Black Friday, e a fine luglio, dopo i saldi estivi. Sono più alte a fine febbraio e a fine agosto: arriva la merce per la stagione successiva e gli ordini sono al minimo.

A fine mese le varianti esaurite sono poche. Un ordine che contiene un articolo esaurito parte quando la merce arriva dal fornitore.

## Avvertenze

Le giacenze possono essere corrette da rettifiche inventariali registrate fino a 35 giorni dopo la rilevazione, più frequenti dopo le conte fisiche di giugno e di dicembre: i valori dell'ultima rilevazione riportata possono quindi cambiare dopo la compilazione della pagina.
"""

PROSA_ACQUISTI = """# Acquisti dai fornitori

Ordini emessi verso i fornitori. I fornitori sono descritti in [[fornitori-e-produzione]], le regole in [[politica-di-riordino]].

## Che cosa riporta la pagina

Le tabelle in fondo alla pagina riportano, per ciascun mese, i pezzi ordinati, l'importo degli ordini e il loro numero, da cui si ricava il costo medio per pezzo. Gli ordini ai fornitori non hanno un mercato. Per un fornitore, una categoria o un prodotto occorre interrogare i dati.

## Andamento e interpretazione

In un anno l'importo degli ordini ai fornitori è circa un terzo del fatturato. Gli ordini si concentrano tra ottobre e dicembre, quando la scorta minima viene alzata in vista del Black Friday e di dicembre e si riassortiscono felpe e giacche, che costano di più.

Circa un ordine su sette arriva dopo la data prevista.

## Avvertenze

L'importo di un ordine può diminuire dopo l'arrivo della merce: quando la consegna è incompleta o non conforme il fornitore emette una nota di credito, registrata entro venti giorni dall'arrivo.
"""

# (nome, titolo, fonti, riga dell'indice, prosa, contratto, viste: (titolo della tabella, misura, formato))
PAGINE = [
    ("vendite-online", "Vendite online", ["shopify-ordini.csv", "piano-ecommerce-2026.pdf"],
     "ordini, fatturato e pezzi venduti per mercato, con sezione dati (ordini, righe d'ordine)",
     PROSA_VENDITE, contratto_vendite,
     [("Numero di ordini per mese e mercato", "numero_ordini", mod_pagine.fmt_intero),
      ("Fatturato per mese e mercato (euro)", "fatturato", mod_pagine.fmt_euro),
      ("Pezzi venduti per mese e mercato", "pezzi_venduti", mod_pagine.fmt_intero),
      ("Fatturato al netto dei rimborsi per mese dell'ordine e mercato (euro)", "fatturato_netto",
       mod_pagine.fmt_euro)]),
    ("sconti-e-promozioni", "Sconti e promozioni", ["shopify-ordini.csv", "calendario-promozionale-2026.xlsx"],
     "uso dei codici sconto per mercato, con sezione dati (ordini)", PROSA_SCONTI, contratto_sconti,
     [("Ordini con sconto per mese e mercato", "ordini_con_sconto", mod_pagine.fmt_intero),
      ("Importo degli sconti per mese e mercato (euro)", "importo_sconti", mod_pagine.fmt_euro),
      ("Numero di ordini per mese e mercato", "numero_ordini", mod_pagine.fmt_intero)]),
    ("resi-e-rimborsi", "Resi e rimborsi", ["shopify-rimborsi.csv", "procedura-resi.pdf"],
     "rimborsi e tasso di reso per mercato, con sezione dati (rimborsi, ordini)", PROSA_RESI, contratto_resi,
     [("Numero di rimborsi per mese del rimborso e mercato", "numero_rimborsi", mod_pagine.fmt_intero),
      ("Importo rimborsato per mese del rimborso e mercato (euro)", "importo_rimborsato", mod_pagine.fmt_euro),
      ("Ordini con rimborso per mese dell'ordine e mercato", "ordini_con_rimborso", mod_pagine.fmt_intero),
      ("Numero di ordini per mese e mercato", "numero_ordini", mod_pagine.fmt_intero)]),
    ("clienti-e-riacquisti", "Clienti e riacquisti", ["shopify-clienti.csv"],
     "nuovi clienti e ordini di riacquisto per mercato, con sezione dati (clienti, ordini)",
     PROSA_CLIENTI, contratto_clienti,
     [("Nuovi clienti per mese e mercato", "nuovi_clienti", mod_pagine.fmt_intero),
      ("Ordini di riacquisto per mese e mercato", "ordini_di_riacquisto", mod_pagine.fmt_intero),
      ("Numero di ordini per mese e mercato", "numero_ordini", mod_pagine.fmt_intero)]),
    ("spedizioni-e-consegne", "Spedizioni e consegne", ["shopify-spedizioni.csv", "contratti-corrieri.pdf"],
     "spedizioni, consegne e ritardi per mercato, con sezione dati (spedizioni)",
     PROSA_SPEDIZIONI, contratto_spedizioni,
     [("Spedizioni per mese di partenza e mercato", "spedizioni", mod_pagine.fmt_intero),
      ("Consegne effettuate per mese di partenza e mercato", "consegne_effettuate", mod_pagine.fmt_intero),
      ("Consegne in ritardo per mese di partenza e mercato", "consegne_in_ritardo", mod_pagine.fmt_intero),
      ("Giorni complessivi di consegna per mese di partenza e mercato", "giorni_di_consegna",
       mod_pagine.fmt_intero)]),
    ("scorte-di-magazzino", "Scorte di magazzino", ["magazzino-giacenze.csv"],
     "giacenze di fine mese, con sezione dati (giacenze)", PROSA_SCORTE, contratto_scorte,
     [("Pezzi in giacenza a fine mese", "pezzi_in_giacenza", mod_pagine.fmt_intero),
      ("Valore delle giacenze a fine mese (euro)", "valore_giacenza", mod_pagine.fmt_euro)]),
    ("acquisti-dai-fornitori", "Acquisti dai fornitori", ["magazzino-ordini-fornitori.csv"],
     "ordini ai fornitori, con sezione dati (ordini ai fornitori)", PROSA_ACQUISTI, contratto_acquisti,
     [("Pezzi ordinati ai fornitori per mese", "pezzi_ordinati", mod_pagine.fmt_intero),
      ("Importo degli ordini ai fornitori per mese (euro)", "importo_ordini_fornitore", mod_pagine.fmt_euro),
      ("Numero di ordini ai fornitori per mese", "numero_ordini_fornitore", mod_pagine.fmt_intero)]),
]

# Domande sulla prosa delle pagine con dati la cui risposta e' anche nel glossario degli indicatori. Le
# configurazioni che ricevono il glossario nelle istruzioni possono rispondere senza leggere la pagina.
NEL_GLOSSARIO = {
    "Perché il fatturato al netto dei rimborsi degli ultimi mesi può ancora diminuire?",
    "A quale mercato viene attribuito un cliente?",
    "A quale mese viene attribuita una spedizione?",
    "Perché l'importo di un ordine a un fornitore può diminuire dopo l'arrivo della merce?",
}

# Spiegazioni che si trovano nella prosa delle pagine con dati: domande, risposta breve, parole attese
FATTI = {
    "vendite-online": [
        (["Perché il fatturato al netto dei rimborsi degli ultimi mesi può ancora diminuire?"],
         "Perché continuano ad arrivare resi per gli ordini di quei mesi",
         [["resi"], ["reso"], ["arrivano"], ["arrivare"], ["dopo l'ordine"]]),
    ],
    "sconti-e-promozioni": [
        (["Perché lo sconto di un ordine non compare tra i valori che possono cambiare dopo la compilazione?"],
         "Perché lo sconto di un ordine non cambia dopo l'acquisto", [["non cambia"], ["non può cambiare"], ["fisso"]]),
    ],
    "resi-e-rimborsi": [
        (["Perché da settembre 2026 il tasso di reso del mercato DACH è salito?"],
         "Perché dal 1° settembre il reso è gratuito anche in quel mercato", [["gratuit"]]),
        (["Perché a settembre 2026 sono stati resi così tanti Jeans Darsena?"],
         "Perché un lotto aveva la cerniera difettosa", [["cerniera"], ["difett"]]),
    ],
    "clienti-e-riacquisti": [
        (["A quale mercato viene attribuito un cliente?"], "Al mercato del paese del suo indirizzo",
         [["indirizzo"], ["paese"]]),
    ],
    "spedizioni-e-consegne": [
        (["Perché a giugno 2026 nel mercato DACH sono aumentate le consegne in ritardo?"],
         "Per lo sciopero nel centro di smistamento di AlpenLogistik a Monaco, dall'8 al 19 giugno",
         [["sciopero"]]),
        (["A quale mese viene attribuita una spedizione?"], "Al mese di partenza", [["partenza"]]),
    ],
    "scorte-di-magazzino": [
        (["Perché le giacenze dell'ultima rilevazione riportata possono ancora cambiare?"],
         "Per le rettifiche inventariali, registrate fino a 35 giorni dopo la rilevazione", [["rettific"]]),
        (["Che cosa succede a un ordine che contiene un articolo esaurito?"],
         "Parte quando la merce arriva dal fornitore", [["arriv", "fornitore"], ["attend"], ["attesa"]]),
    ],
    "acquisti-dai-fornitori": [
        (["Perché l'importo di un ordine a un fornitore può diminuire dopo l'arrivo della merce?"],
         "Per una nota di credito, quando la consegna è incompleta o non conforme",
         [["nota di credito"], ["note di credito"]]),
        (["Perché in autunno si ordina di più ai fornitori?"],
         "Perché la scorta minima viene alzata in vista del Black Friday e di dicembre, e si riassortiscono felpe "
         "e giacche", [["scorta minima"], ["black friday"], ["felpe"], ["giacche"]]),
    ],
}

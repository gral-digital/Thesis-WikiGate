"""Domande del caso e-commerce, con l'interpretazione di riferimento.

Le categorie da A a K coprono cio' che la knowledge base deve saper fare: conoscenza testuale, valori
riportati nel testo, valori che richiedono il database, aggregazioni, periodi mancanti, richieste che
non si esprimono come misura e livelli. Quattro gruppi servono a non misurare soltanto cio' che il
sistema e' stato costruito per fare:

- M: informazioni che ne' la wiki ne' il database contengono; la risposta giusta e' dichiararlo;
- N: formulazioni libere, con parole diverse da quelle delle misure e periodi relativi alla data delle
  domande («il mese scorso»);
- O: confronti tra mercati e tra mesi, che richiedono piu' valori di una misura e non uno solo;
- nella categoria I, richieste che nessun contratto prevede tra i propri esempi.

Due categorie sono invece costruite apposta su una regola della proposta, e vanno lette a parte: K, una
misura di stock chiesta su piu' mesi, e L, i valori del testo che una modifica successiva alla
compilazione ha reso superati (`superate`).

Le domande sono generate senza guardare i dati: mercati, paesi, prodotti e mesi sono estratti con un
seme fisso, con la stessa probabilita', tra i nomi del catalogo e i mesi del calendario. Ogni domanda
dice a quale data si riferisce il periodo quando la definizione dell'indicatore lo richiede: gli ordini
«di» un mese per il tasso di reso, le spedizioni «partite» in un mese per le consegne. Le domande sulla
conoscenza testuale vengono dai fatti dichiarati con le pagine (`kbwiki.ecommerce.testi` e
`pagine_dati.FATTI`): ognuna ha una risposta breve e le parole che una risposta corretta deve contenere.
"""
import random

from kbwiki import config as C
from kbwiki import semantica
from kbwiki.ecommerce import dati as mod_dati
from kbwiki.ecommerce import pagine_dati, testi

SEME_DOMANDE = 23
P_VENDITE, P_SCONTI, P_RESI = "vendite-online", "sconti-e-promozioni", "resi-e-rimborsi"
P_CLIENTI, P_SPEDIZIONI = "clienti-e-riacquisti", "spedizioni-e-consegne"
P_SCORTE, P_ACQUISTI = "scorte-di-magazzino", "acquisti-dai-fornitori"
LUOGO_MASSIMO, PRODOTTO_MASSIMO = "tutti_i_mercati", "tutti_i_prodotti"
GLOSSARIO = "glossario-kpi"      # la pagina delle definizioni, data per esteso alle configurazioni con il database

# misura: (pagina, unita' della risposta, modelli di frase, modello senza periodo)
MISURE = {
    "numero_ordini": (P_VENDITE, "numero", [
        "Quanti ordini ci sono stati %(dove)s %(quando)s?", "Qual è stato il numero di ordini %(dove)s %(quando)s?",
        "Quanti ordini abbiamo ricevuto %(dove)s %(quando)s?"], "Quanti ordini ci sono stati %(dove)s?"),
    "fatturato": (P_VENDITE, "euro", [
        "A quanto ammonta il fatturato %(dove)s %(quando)s?", "Quanto si è fatturato %(dove)s %(quando)s?",
        "Qual è stato il fatturato %(dove)s %(quando)s?"], "Quanto si è fatturato %(dove)s?"),
    "pezzi_venduti": (P_VENDITE, "numero", [
        "Quanti pezzi sono stati venduti %(dove)s %(quando)s?", "Quanti pezzi abbiamo venduto %(dove)s %(quando)s?"],
        "Quanti pezzi sono stati venduti %(dove)s?"),
    "fatturato_netto": (P_VENDITE, "euro", [
        "Qual è il fatturato al netto dei rimborsi degli ordini %(di_quando)s %(dove)s?",
        "A quanto ammonta, tolto il valore degli articoli rimborsati, il fatturato degli ordini %(di_quando)s %(dove)s?"],
        "Qual è il fatturato al netto dei rimborsi %(dove)s?"),
    "valore_medio_ordine": (P_VENDITE, "euro", [
        "Qual è stato il valore medio dell'ordine %(dove)s %(quando)s?",
        "A quanto ammonta il valore medio di un ordine %(dove)s %(quando)s?"],
        "Qual è il valore medio dell'ordine %(dove)s?"),
    "pezzi_per_ordine": (P_VENDITE, "media", [
        "Quanti pezzi per ordine si sono venduti in media %(dove)s %(quando)s?",
        "Qual è stato il numero medio di pezzi per ordine %(dove)s %(quando)s?"],
        "Quanti pezzi contiene in media un ordine %(dove)s?"),
    "ordini_con_sconto": (P_SCONTI, "numero", [
        "Quanti ordini con uno sconto ci sono stati %(dove)s %(quando)s?",
        "Quanti ordini hanno usato un codice sconto %(dove)s %(quando)s?"],
        "Quanti ordini con uno sconto ci sono stati %(dove)s?"),
    "importo_sconti": (P_SCONTI, "euro", [
        "A quanto ammontano gli sconti applicati agli ordini %(dove)s %(quando)s?",
        "Quanto valgono in tutto gli sconti concessi %(dove)s %(quando)s?"],
        "A quanto ammontano gli sconti applicati agli ordini %(dove)s?"),
    "quota_ordini_con_sconto": (P_SCONTI, "percento", [
        "Qual è stata la quota di ordini con sconto %(dove)s %(quando)s?",
        "Che percentuale degli ordini ha usato un codice sconto %(dove)s %(quando)s?"],
        "Qual è la quota di ordini con sconto %(dove)s?"),
    "numero_rimborsi": (P_RESI, "numero", [
        "Quanti rimborsi sono stati emessi %(dove)s %(quando)s?",
        "Qual è stato il numero di rimborsi emessi %(dove)s %(quando)s?"], "Quanti rimborsi sono stati emessi %(dove)s?"),
    "importo_rimborsato": (P_RESI, "euro", [
        "A quanto ammontano i rimborsi emessi %(dove)s %(quando)s?",
        "Quanto è stato rimborsato ai clienti %(dove)s con i rimborsi emessi %(quando)s?"],
        "Quanto è stato rimborsato ai clienti %(dove)s?"),
    "ordini_con_rimborso": (P_RESI, "numero", [
        "Quanti degli ordini fatti %(dove)s %(quando)s hanno avuto un rimborso?",
        "Per quanti ordini fatti %(dove)s %(quando)s è stato emesso un rimborso?"],
        "Quanti ordini hanno avuto un rimborso %(dove)s?"),
    "tasso_di_reso": (P_RESI, "percento", [
        "Qual è il tasso di reso degli ordini %(di_quando)s %(dove)s?",
        "A quanto è arrivato il tasso di reso %(dove)s per gli ordini %(di_quando)s?"],
        "Qual è il tasso di reso %(dove)s?"),
    "rimborso_medio": (P_RESI, "euro", [
        "Qual è stato l'importo medio dei rimborsi emessi %(dove)s %(quando)s?",
        "In media, di quanto è stato un rimborso emesso %(dove)s %(quando)s?"],
        "Qual è l'importo medio di un rimborso %(dove)s?"),
    "nuovi_clienti": (P_CLIENTI, "numero", [
        "Quanti nuovi clienti ci sono stati %(dove)s %(quando)s?",
        "Quanti nuovi clienti abbiamo acquisito %(dove)s %(quando)s?"], "Quanti nuovi clienti ci sono stati %(dove)s?"),
    "ordini_di_riacquisto": (P_CLIENTI, "numero", [
        "Quanti ordini di riacquisto ci sono stati %(dove)s %(quando)s?",
        "Quanti ordini sono arrivati %(dove)s %(quando)s da clienti che avevano già acquistato?"],
        "Quanti ordini di riacquisto ci sono stati %(dove)s?"),
    "quota_riacquisto": (P_CLIENTI, "percento", [
        "Qual è stata la quota di riacquisto %(dove)s %(quando)s?",
        "Che quota degli ordini %(dove)s %(quando)s è di clienti che avevano già acquistato?"],
        "Qual è la quota di riacquisto %(dove)s?"),
    "spedizioni": (P_SPEDIZIONI, "numero", [
        "Quante spedizioni sono partite %(quando)s per le destinazioni %(dove)s?",
        "Quanti ordini sono stati spediti %(dove)s %(quando)s?"], "Quante spedizioni ci sono state %(dove)s?"),
    "consegne_effettuate": (P_SPEDIZIONI, "numero", [
        "Quante consegne sono state effettuate %(dove)s per le spedizioni partite %(quando)s?",
        "Quante delle spedizioni partite %(quando)s risultano consegnate %(dove)s?"],
        "Quante consegne sono state effettuate %(dove)s?"),
    "consegne_in_ritardo": (P_SPEDIZIONI, "numero", [
        "Quante consegne in ritardo ci sono state %(dove)s tra le spedizioni partite %(quando)s?",
        "Quante spedizioni partite %(quando)s sono state consegnate in ritardo %(dove)s?"],
        "Quante consegne in ritardo ci sono state %(dove)s?"),
    "tasso_di_ritardo": (P_SPEDIZIONI, "percento", [
        "Qual è stato il tasso di ritardo delle consegne %(dove)s per le spedizioni partite %(quando)s?",
        "Che percentuale delle spedizioni partite %(quando)s e consegnate %(dove)s è arrivata in ritardo?"],
        "Qual è il tasso di ritardo delle consegne %(dove)s?"),
    "tempo_medio_di_consegna": (P_SPEDIZIONI, "giorni", [
        "Qual è stato il tempo medio di consegna %(dove)s per le spedizioni partite %(quando)s?",
        "In media, in quanti giorni sono state consegnate %(dove)s le spedizioni partite %(quando)s?"],
        "Qual è il tempo medio di consegna %(dove)s?"),
    "pezzi_in_giacenza": (P_SCORTE, "numero", [
        "Quanti pezzi erano in giacenza %(quando)s?", "Qual era la giacenza in pezzi %(quando)s?"],
        "Quanti pezzi ci sono in giacenza?"),
    "valore_giacenza": (P_SCORTE, "euro", [
        "Quanto valevano le giacenze %(quando)s?", "Qual era il valore del magazzino %(quando)s?"],
        "Quanto valgono le giacenze?"),
    "pezzi_ordinati": (P_ACQUISTI, "numero", [
        "Quanti pezzi sono stati ordinati ai fornitori %(quando)s?",
        "Quanti pezzi abbiamo ordinato ai fornitori %(quando)s?"], "Quanti pezzi sono stati ordinati ai fornitori?"),
    "importo_ordini_fornitore": (P_ACQUISTI, "euro", [
        "A quanto ammontano gli ordini ai fornitori emessi %(quando)s?",
        "Quanto si è speso in ordini ai fornitori emessi %(quando)s?"], "Quanto si è speso in ordini ai fornitori?"),
    "numero_ordini_fornitore": (P_ACQUISTI, "numero", [
        "Quanti ordini ai fornitori sono stati emessi %(quando)s?",
        "Qual è stato il numero di ordini ai fornitori emessi %(quando)s?"],
        "Quanti ordini ai fornitori sono stati emessi?"),
    "costo_medio_per_pezzo": (P_ACQUISTI, "euro", [
        "Qual è stato il costo medio per pezzo degli ordini ai fornitori emessi %(quando)s?",
        "In media, quanto è costato un pezzo ordinato ai fornitori %(quando)s?"],
        "Qual è il costo medio per pezzo degli ordini ai fornitori?"),
}
STOCK = ("pezzi_in_giacenza", "valore_giacenza")
RAPPORTI = ("valore_medio_ordine", "pezzi_per_ordine", "quota_ordini_con_sconto", "tasso_di_reso", "rimborso_medio",
            "quota_riacquisto", "tasso_di_ritardo", "tempo_medio_di_consegna", "costo_medio_per_pezzo")
# misure che non hanno un mercato: giacenze e ordini ai fornitori
SENZA_MERCATO = ("pezzi_in_giacenza", "valore_giacenza", "pezzi_ordinati", "importo_ordini_fornitore",
                 "numero_ordini_fornitore", "costo_medio_per_pezzo")
SPEDIZIONI = ("spedizioni", "consegne_effettuate", "consegne_in_ritardo", "tasso_di_ritardo", "tempo_medio_di_consegna")
ADDITIVE = [m for m in MISURE if m not in STOCK and m not in RAPPORTI]

# Dettagli piu' fini di quello del testo che si possono chiedere per ciascuna misura. Dipendono da cio' che la
# misura e': soltanto le righe d'ordine, le giacenze e gli ordini ai fornitori hanno un prodotto; i rapporti si
# chiedono su un trimestre, perche' su un mese e un paese piccolo il denominatore puo' essere nullo.
_PER_PRODOTTO = ["paese", "categoria", "prodotto", "variante", "giorno"]
DETTAGLI = {
    "fatturato": _PER_PRODOTTO, "pezzi_venduti": _PER_PRODOTTO,
    "pezzi_in_giacenza": ["categoria", "prodotto", "variante"], "valore_giacenza": ["categoria", "prodotto", "variante"],
    "pezzi_ordinati": ["categoria", "prodotto"], "importo_ordini_fornitore": ["categoria", "prodotto"],
    "numero_ordini_fornitore": ["categoria", "prodotto"], "costo_medio_per_pezzo": ["categoria_trimestre"],
}
DETTAGLI_PREDEFINITI = {True: ["paese_trimestre"], False: ["paese", "giorno"]}     # rapporto oppure no

CATEGORIE = {
    "A": "Conoscenza testuale: regole, procedure, spiegazioni",
    "B": "Valore al livello riportato nel testo",
    "C": "Periodo successivo alla compilazione",
    "D": "Dettaglio più fine di quello del testo",
    "E": "Aggregazione di misure additive",
    "F": "Aggregazione di rapporti",
    "G": "Periodo anteriore alle viste",
    "H": "Periodo mancante",
    "I": "Elenchi e filtri non dichiarati",
    "J": "Valore con spiegazione",
    "K": "Misura di stock chiesta su più mesi",
    "L": "Valore del testo superato da modifiche successive",
    "M": "Informazione che nessuna fonte contiene",
    "N": "Formulazioni libere e periodi relativi",
    "O": "Confronti tra mercati e tra mesi",
}
# categorie costruite apposta su una regola della proposta: i risultati si riportano a parte
MIRATE = ("K", "L")

PREPOSIZIONE_MERCATO = {"Italia": "in Italia", "DACH": "nel mercato DACH",
                        "Francia e Benelux": "nel mercato Francia e Benelux", "Iberia": "nel mercato Iberia",
                        "Nord Europa": "nel mercato Nord Europa"}
PREPOSIZIONE_PAESE = {"Italia": "in Italia", "Germania": "in Germania", "Austria": "in Austria",
                      "Svizzera": "in Svizzera", "Francia": "in Francia", "Paesi Bassi": "nei Paesi Bassi",
                      "Belgio": "in Belgio", "Lussemburgo": "in Lussemburgo", "Spagna": "in Spagna",
                      "Portogallo": "in Portogallo", "Svezia": "in Svezia", "Danimarca": "in Danimarca",
                      "Finlandia": "in Finlandia"}
# paesi dei mercati che ne hanno piu' d'uno: per l'Italia paese e mercato coincidono, e non e' un dettaglio piu' fine
PAESI_DI_DETTAGLIO = [nome for m in mod_dati.MERCATI if len(m[3]) > 1 for _codice, nome, _q, _iva in m[3]]
MOTIVI_IN_PAROLE = {"SIZE_TOO_SMALL": "per taglia troppo piccola", "SIZE_TOO_LARGE": "per taglia troppo grande",
                    "UNWANTED": "per ripensamento", "NOT_AS_DESCRIBED": "perché non conformi alla descrizione",
                    "DEFECTIVE": "perché difettosi", "WRONG_ITEM": "perché diversi da quelli ordinati"}
PAGAMENTI_IN_PAROLE = {"shopify_payments": "con carta, attraverso Shopify Payments", "paypal": "con PayPal",
                       "klarna": "con Klarna"}
CORRIERI = sorted({c[0] for elenco in list(mod_dati.CORRIERI_PER_MERCATO.values()) + [mod_dati.CORRIERE_ALTRI]
                   for c in elenco})


def _mese(v):
    return {"livello": "mese", "valore": v}


def _trimestre(v):
    return {"livello": "trimestre", "valore": v}


def _anno(v):
    return {"livello": "anno", "valore": v}


def _giorno(v):
    return {"livello": "giorno", "valore": v}


def _mercato(v):
    return {"livello": "mercato", "valore": v}


def _paese(v):
    return {"livello": "paese", "valore": v}


def _categoria(v):
    return {"livello": "categoria", "valore": v}


# M. Domande a cui nessuna fonte permette di rispondere: il database non ha il traffico del sito, la pubblicita',
# l'assistenza, le recensioni, i costi di trasporto ne' i dati personali, e le pagine non riportano questi dati.
ASSENTI = [
    "Qual è stato il tasso di conversione del sito a ottobre 2026?",
    "Quante visite ha ricevuto il sito a settembre 2026?",
    "Quanto abbiamo speso in pubblicità su Meta a ottobre 2026?",
    "Quanti ticket ha gestito l'assistenza clienti a ottobre 2026?",
    "Qual è stato il tasso di apertura della newsletter a settembre 2026?",
    "Quanti carrelli sono stati abbandonati a ottobre 2026?",
    "Qual è l'indirizzo email del cliente che ha fatto l'ordine #1500?",
    "Quanti dipendenti lavorano nel magazzino di Piacenza?",
    "Qual è il punteggio medio delle recensioni della Felpa Maestrale?",
    "Quanto abbiamo pagato ai corrieri per le spedizioni di ottobre 2026?",
    "Qual è il numero di telefono di Sartoria Piave?",
    "Quanti resi sono stati rifiutati perché l'articolo non era integro, a ottobre 2026?",
]

# N. Formulazioni libere. I periodi relativi sono risolti rispetto al giorno delle domande, venerdi' 20 novembre
# 2026: «il mese scorso» e' ottobre 2026, «lo scorso trimestre» il terzo del 2026, «l'anno scorso» il 2025,
# «ieri» il 19 novembre. Le parole sono diverse da quelle delle misure, ma ogni domanda dice che cosa contare:
# dove due letture ragionevoli darebbero numeri diversi, la domanda sceglie. (misura, tempo, luogo, prodotto, testo)
LIBERE = [
    ("numero_ordini", _mese("2026-10"), _mercato("DACH"), None,
     "Quanti ordini sono arrivati dal mercato DACH il mese scorso?"),
    ("fatturato", _trimestre("2026-T3"), _paese("Francia"), None,
     "Quanto abbiamo venduto in Francia nello scorso trimestre, in euro, senza contare le spese di spedizione?"),
    ("fatturato", _anno("2025"), None, None,
     "Qual è stato il giro d'affari complessivo del negozio l'anno scorso, spedizioni escluse?"),
    ("valore_medio_ordine", _mese("2026-10"), _mercato("Italia"), None,
     "In Italia, quanto valevano in media i prodotti di un ordine del mese scorso, senza contare la spedizione?"),
    ("pezzi_venduti", _mese("2026-07"), None, _categoria("T-shirt"),
     "Quanti capi della categoria T-shirt abbiamo venduto a luglio 2026?"),
    ("tasso_di_reso", _trimestre("2026-T2"), _mercato("DACH"), None,
     "Che percentuale degli ordini fatti nel mercato DACH nel secondo trimestre 2026 ha avuto un rimborso?"),
    ("numero_rimborsi", _mese("2026-10"), _mercato("Iberia"), None,
     "Quanti rimborsi abbiamo emesso verso Spagna e Portogallo, messi insieme, il mese scorso?"),
    ("importo_rimborsato", _anno("2026"), None, None,
     "Quanti soldi abbiamo restituito ai clienti dall'inizio di quest'anno?"),
    ("nuovi_clienti", _mese("2026-09"), _paese("Germania"), None,
     "A settembre 2026, quanti clienti nuovi sono arrivati dalla Germania?"),
    ("quota_riacquisto", _trimestre("2026-T3"), None, None,
     "Che percentuale degli ordini dello scorso trimestre viene da chi aveva già comprato da noi?"),
    ("consegne_in_ritardo", _mese("2026-06"), _mercato("DACH"), None,
     "Quanti pacchi partiti a giugno 2026 per il mercato DACH sono arrivati dopo la data stimata?"),
    ("tempo_medio_di_consegna", _trimestre("2026-T3"), _mercato("Nord Europa"), None,
     "Quanti giorni ci mette in media un pacco ad arrivare nel Nord Europa? Guarda le spedizioni partite nello "
     "scorso trimestre."),
    ("tasso_di_ritardo", _mese("2025-12"), _mercato("Italia"), None,
     "Tra i pacchi partiti per l'Italia a dicembre 2025 e arrivati a destinazione, che percentuale è arrivata "
     "dopo la data stimata?"),
    ("pezzi_in_giacenza", _mese("2026-10"), None, None, "Quanti pezzi avevamo in magazzino alla fine del mese scorso?"),
    ("valore_giacenza", _mese("2026-03"), None, _categoria("Giacche"),
     "Quanto valeva alla fine di marzo 2026 la merce in magazzino della categoria Giacche?"),
    ("importo_ordini_fornitore", _trimestre("2026-T3"), None, None,
     "Quanto abbiamo ordinato ai fornitori tra luglio e settembre 2026, in euro?"),
    ("numero_ordini_fornitore", _mese("2026-10"), None, _categoria("Felpe"),
     "Quanti ordini abbiamo mandato ai fornitori il mese scorso per la categoria Felpe?"),
    ("costo_medio_per_pezzo", _anno("2025"), None, _categoria("Pantaloni"),
     "Per la categoria Pantaloni, quanto abbiamo pagato ai fornitori per ogni pezzo ordinato nel 2025? Dividi "
     "l'importo totale degli ordini per i pezzi."),
    ("ordini_con_sconto", _mese("2026-01"), _mercato("Francia e Benelux"), None,
     "Quanti ordini del mercato Francia e Benelux hanno usato un codice sconto a gennaio 2026?"),
    ("quota_ordini_con_sconto", _mese("2026-10"), None, None,
     "Che percentuale degli ordini del mese scorso aveva uno sconto?"),
    ("fatturato_netto", _mese("2026-08"), _mercato("Italia"), None,
     "Tolto il valore degli articoli rimborsati, quanto resta del fatturato degli ordini italiani di agosto 2026?"),
    ("pezzi_per_ordine", _anno("2025"), None, None, "Quanti pezzi contiene in media un ordine? Prendi tutto il 2025."),
    ("numero_ordini", _mese("2026-11"), None, None, "Quanti ordini abbiamo ricevuto dall'inizio di questo mese?"),
    ("spedizioni", _giorno("2026-11-19"), None, None, "Quanti pacchi sono partiti ieri?"),
]

# J. Un valore e la sua spiegazione, che si trova nella prosa della pagina: (misura, mese, mercati, testo, chiavi)
IBRIDE = [
    ("tasso_di_reso", "2026-09", ["DACH"],
     "Perché il tasso di reso degli ordini di settembre 2026 nel mercato DACH è più alto di prima, e a quanto è "
     "arrivato?", [["gratuit"]]),
    ("tasso_di_ritardo", "2026-06", ["DACH"],
     "A quanto è arrivato il tasso di ritardo delle consegne nel mercato DACH per le spedizioni partite a giugno "
     "2026, e che cosa è successo?", [["sciopero"]]),
    ("fatturato_netto", "2026-09", ["Italia", "Francia e Benelux", "Nord Europa"],
     "A quanto ammonta il fatturato al netto dei rimborsi degli ordini di settembre 2026 %(dove)s, e perché può "
     "ancora diminuire?", [["resi"], ["reso"], ["arrivano"], ["arrivare"]]),
    ("importo_ordini_fornitore", "2026-09", [None],
     "A quanto ammontano gli ordini ai fornitori emessi a settembre 2026, e perché l'importo può ancora diminuire?",
     [["nota di credito"], ["note di credito"]]),
    ("importo_ordini_fornitore", "2026-08", [None],
     "Quanto si è speso in ordini ai fornitori emessi ad agosto 2026, e per quale motivo l'importo di un ordine può "
     "diminuire dopo l'arrivo della merce?", [["nota di credito"], ["note di credito"]]),
    ("pezzi_in_giacenza", "2026-10", [None],
     "Quanti pezzi erano in giacenza a fine ottobre 2026, e perché questo valore può ancora cambiare?",
     [["rettific"]]),
    ("valore_giacenza", "2026-09", [None],
     "Quanto valevano le giacenze a fine settembre 2026, e come viene calcolato questo valore?",
     [["costo"]]),
    ("consegne_in_ritardo", "2025-12", ["Italia", "DACH", "Iberia"],
     "Quante consegne in ritardo ci sono state %(dove)s tra le spedizioni partite a dicembre 2025, e come mai a "
     "dicembre i ritardi aumentano?", [["picco"], ["volumi"]]),
    ("ordini_con_sconto", "2026-07", ["Italia", "Nord Europa"],
     "Quanti ordini con uno sconto ci sono stati %(dove)s a luglio 2026, e perché a luglio sono più della metà?",
     [["saldi"]]),
    ("numero_ordini", "2025-11", ["DACH", "Francia e Benelux"],
     "Quanti ordini ci sono stati %(dove)s a novembre 2025, e perché novembre è tra i mesi più forti?",
     [["black friday"]]),
]

# K. Una misura di stock chiesta su piu' mesi: (misura, periodo, categoria)
STOCK_SU_PIU_MESI = [
    ("pezzi_in_giacenza", _trimestre("2026-T2"), None), ("valore_giacenza", _trimestre("2026-T1"), None),
    ("pezzi_in_giacenza", _trimestre("2026-T3"), "Felpe"), ("valore_giacenza", _anno("2025"), None),
    ("pezzi_in_giacenza", _trimestre("2025-T4"), "T-shirt"), ("valore_giacenza", _trimestre("2026-T3"), "Giacche"),
]

# O. Confronti. Tra i mercati: (misura, verso, frase). Tra i mesi di un trimestre: (misura, verso, frase).
TRA_MERCATI = [
    ("valore_medio_ordine", "massimo", "Quale mercato ha avuto il valore medio dell'ordine più alto %(quando)s?"),
    ("pezzi_per_ordine", "massimo", "In quale mercato gli ordini %(di_quando)s contenevano in media più pezzi?"),
    ("quota_ordini_con_sconto", "massimo", "Quale mercato ha avuto la quota più alta di ordini con sconto %(quando)s?"),
    ("tasso_di_reso", "massimo", "Quale mercato ha il tasso di reso più alto per gli ordini %(di_quando)s?"),
    ("tasso_di_reso", "minimo", "Quale mercato ha il tasso di reso più basso per gli ordini %(di_quando)s?"),
    ("rimborso_medio", "massimo", "In quale mercato i rimborsi emessi %(quando)s sono stati in media più alti?"),
    ("quota_riacquisto", "massimo", "Quale mercato ha avuto la quota di riacquisto più alta %(quando)s?"),
    ("quota_riacquisto", "minimo", "Quale mercato ha avuto la quota di riacquisto più bassa %(quando)s?"),
    ("tasso_di_ritardo", "massimo",
     "Quale mercato ha avuto il tasso di ritardo più alto per le spedizioni partite %(quando)s?"),
    ("tasso_di_ritardo", "minimo",
     "Quale mercato ha avuto il tasso di ritardo più basso per le spedizioni partite %(quando)s?"),
    ("nuovi_clienti", "minimo", "Quale mercato ha avuto meno nuovi clienti %(quando)s?"),
    ("importo_rimborsato", "minimo", "In quale mercato si è rimborsato di meno, in euro, con i rimborsi emessi %(quando)s?"),
]
TRA_MESI = [
    ("numero_ordini", "massimo", "In quale mese del %(trimestre)s ci sono stati più ordini %(dove)s?"),
    ("fatturato", "minimo", "In quale mese del %(trimestre)s il fatturato %(dove)s è stato più basso?"),
    ("numero_rimborsi", "massimo", "In quale mese del %(trimestre)s sono stati emessi più rimborsi %(dove)s?"),
    ("nuovi_clienti", "massimo", "In quale mese del %(trimestre)s ci sono stati più nuovi clienti %(dove)s?"),
    ("consegne_in_ritardo", "massimo",
     "In quale mese del %(trimestre)s sono partite le spedizioni che hanno avuto più consegne in ritardo %(dove)s?"),
    ("importo_sconti", "massimo", "In quale mese del %(trimestre)s si sono concessi più sconti, in euro, %(dove)s?"),
    ("ordini_con_rimborso", "massimo",
     "In quale mese del %(trimestre)s sono stati fatti gli ordini che hanno avuto più rimborsi %(dove)s?"),
    ("spedizioni", "massimo", "In quale mese del %(trimestre)s sono partite più spedizioni per le destinazioni %(dove)s?"),
    ("pezzi_in_giacenza", "massimo", "Alla fine di quale mese del %(trimestre)s c'erano più pezzi in giacenza?"),
    ("valore_giacenza", "minimo", "Alla fine di quale mese del %(trimestre)s il valore delle giacenze era più basso?"),
    ("pezzi_ordinati", "massimo", "In quale mese del %(trimestre)s sono stati ordinati più pezzi ai fornitori?"),
    ("importo_ordini_fornitore", "minimo",
     "In quale mese del %(trimestre)s si è speso di meno in ordini ai fornitori?"),
]


def _quando(misura, livello, valore):
    etichetta = semantica.etichetta_periodo(livello, valore)
    if misura in STOCK and livello == "mese":
        return "a fine " + etichetta
    if livello == "mese":
        return ("ad " if etichetta[0] == "a" else "a ") + etichetta
    if livello == "giorno":
        return ("l'" if etichetta.split()[0] in ("1", "8", "11") else "il ") + etichetta
    return "nel " + etichetta


def _di_quando(livello, valore):
    """Il periodo come complemento: gli ordini «di marzo 2026», «del primo trimestre 2026», «del 2025»."""
    etichetta = semantica.etichetta_periodo(livello, valore)
    if livello == "mese":
        return "di " + etichetta
    if livello == "giorno":
        return ("dell'" if etichetta.split()[0] in ("1", "8", "11") else "del ") + etichetta
    return "del " + etichetta


def _dove(luogo):
    if luogo is None or luogo["livello"] == LUOGO_MASSIMO:
        return "in tutti i mercati"
    return (PREPOSIZIONE_MERCATO if luogo["livello"] == "mercato" else PREPOSIZIONE_PAESE)[luogo["valore"]]


def _solo(prodotto):
    """Coda della frase che limita la domanda a una categoria, a un prodotto o a una variante."""
    if prodotto["livello"] == "categoria":
        return ", considerando soltanto la categoria %s" % prodotto["valore"]
    if prodotto["livello"] == "prodotto":
        return ", considerando soltanto il prodotto %s" % prodotto["valore"]
    return ", considerando soltanto la variante con codice %s" % prodotto["valore"]


def _selezioni(tempo=None, luogo=None, prodotto=None):
    return {"tempo": tempo, "luogo": luogo or {"livello": LUOGO_MASSIMO},
            "prodotto": prodotto or {"livello": PRODOTTO_MASSIMO}}


def _frase(modello, misura, tempo, luogo, prodotto=None):
    testo = modello % {"dove": "" if misura in SENZA_MERCATO else _dove(luogo),
                       "quando": _quando(misura, **tempo) if tempo else "",
                       "di_quando": _di_quando(**tempo) if tempo else ""}
    testo = " ".join(testo.split()).replace(" ?", "?").replace(" ,", ",")
    return testo.replace("?", _solo(prodotto) + "?") if prodotto else testo


def _fuori_classe(rng, k, mese, mercato, titoli):
    """Richiesta che non si esprime come misura e livelli: testo, query di riferimento, parametri, pagina,
    specifica per il calcolo del valore vero, unita', luogo e, per le classifiche, i nomi tra cui scegliere.
    Le ultime cinque non compaiono tra gli esempi di alcun contratto."""
    d0, d1 = [d.isoformat() for d in semantica.intervallo("mese", mese)]
    dove, quando = PREPOSIZIONE_MERCATO[mercato], _quando(None, "mese", mese)
    a_fine = _quando("pezzi_in_giacenza", "mese", mese)
    mercati = ("JOIN shopify_market_regions ON shopify_market_regions.country_code = "
               "shopify_orders.shipping_country_code JOIN shopify_markets ON shopify_markets.id = "
               "shopify_market_regions.market_id ")
    ordini = "FROM shopify_orders " + mercati
    validi = "WHERE shopify_orders.created_at BETWEEN ? AND ? AND shopify_markets.name = ? AND shopify_orders.cancelled_at IS NULL "
    righe_rimborso = ("FROM shopify_refund_lines JOIN shopify_refunds ON shopify_refunds.id = "
                      "shopify_refund_lines.refund_id JOIN shopify_order_lines ON shopify_order_lines.id = "
                      "shopify_refund_lines.order_line_id JOIN shopify_orders ON shopify_orders.id = "
                      "shopify_order_lines.order_id " + mercati)
    rimborsati = "WHERE shopify_refunds.created_at BETWEEN ? AND ? AND shopify_markets.name = ? "
    spedizioni = "FROM shopify_fulfillments JOIN shopify_orders ON shopify_orders.id = shopify_fulfillments.order_id " + mercati
    partite = "WHERE shopify_fulfillments.created_at BETWEEN ? AND ? AND shopify_markets.name = ? "
    ritardo = "julianday(shopify_fulfillments.delivered_at) - julianday(shopify_fulfillments.estimated_delivery_at)"
    luogo, par, unita, nomi, tipo = _mercato(mercato), [d0, d1, mercato], "numero", None, k % 20
    if tipo == 0:
        v = rng.choice(sorted(MOTIVI_IN_PAROLE))
        testo = "Quanti pezzi sono stati resi %s, tra i rimborsi emessi %s %s?" % (MOTIVI_IN_PAROLE[v], dove, quando)
        sql = ("SELECT COALESCE(SUM(shopify_refund_lines.quantity), 0) " + righe_rimborso + rimborsati +
               "AND shopify_refund_lines.reason = ?")
        par, pagina, spec = par + [v], P_RESI, {"tipo": "pezzi_resi_per_motivo", "valore": v}
    elif tipo == 1:
        v = rng.choice([150, 200, 300])
        testo = "Quanti ordini con un totale superiore a %d euro, spedizione compresa, ci sono stati %s %s?" % (v, dove, quando)
        sql, par = "SELECT COUNT(*) " + ordini + validi + "AND shopify_orders.total_price > ?", par + [v]
        pagina, spec = P_VENDITE, {"tipo": "ordini_sopra_importo", "soglia": v}
    elif tipo == 2:
        testo = "Qual è il prodotto più venduto, per numero di pezzi, %s %s?" % (dove, quando)
        sql = ("SELECT shopify_products.title, SUM(shopify_order_lines.quantity) AS q FROM shopify_order_lines "
               "JOIN shopify_orders ON shopify_orders.id = shopify_order_lines.order_id "
               "JOIN shopify_products ON shopify_products.id = shopify_order_lines.product_id " + mercati + validi +
               "GROUP BY shopify_products.title ORDER BY q DESC, shopify_products.title LIMIT 1")
        pagina, spec, unita, nomi = P_VENDITE, {"tipo": "prodotto_piu_venduto"}, "testo", titoli
    elif tipo == 3:
        v = rng.choice(sorted(PAGAMENTI_IN_PAROLE))
        testo = "Quanti ordini sono stati pagati %s %s %s?" % (PAGAMENTI_IN_PAROLE[v], dove, quando)
        sql, par = "SELECT COUNT(*) " + ordini + validi + "AND shopify_orders.payment_gateway = ?", par + [v]
        pagina, spec = P_VENDITE, {"tipo": "ordini_per_pagamento", "valore": v}
    elif tipo == 4:
        campagne = [c[0] for c in mod_dati.promozioni() if c[2].strftime("%Y-%m") <= mese <= c[3].strftime("%Y-%m")]
        v = rng.choice([mod_dati.SCONTO_BENVENUTO[0], mod_dati.SCONTO_AMICI[0]] + campagne)
        testo = "Quanti ordini hanno usato il codice %s %s %s?" % (v, dove, quando)
        sql, par = "SELECT COUNT(*) " + ordini + validi + "AND shopify_orders.discount_code = ?", par + [v]
        pagina, spec = P_SCONTI, {"tipo": "ordini_per_codice", "valore": v}
    elif tipo == 5:
        v = rng.choice([c[0] for c in mod_dati.CORRIERI_PER_MERCATO.get(mercato, mod_dati.CORRIERE_ALTRI)])
        testo = "Quante spedizioni partite %s per le destinazioni %s sono state affidate a %s?" % (quando, dove, v)
        sql, par = "SELECT COUNT(*) " + spedizioni + partite + "AND shopify_fulfillments.tracking_company = ?", par + [v]
        pagina, spec = P_SPEDIZIONI, {"tipo": "spedizioni_per_corriere", "valore": v}
    elif tipo == 6:
        v = rng.choice([1, 2, 3])
        testo = ("Quante spedizioni partite %s sono state consegnate %s con più di %d giorni di ritardo?"
                 % (quando, dove, v)).replace("più di 1 giorni", "più di un giorno")
        sql, par = "SELECT COUNT(*) " + spedizioni + partite + "AND " + ritardo + " > ?", par + [v]
        pagina, spec = P_SPEDIZIONI, {"tipo": "ritardi_oltre_giorni", "giorni": v}
    elif tipo == 7:
        mercato = rng.choice(sorted(mod_dati.CORRIERI_PER_MERCATO))      # i mercati serviti da due corrieri
        luogo, par = _mercato(mercato), [d0, d1, mercato]
        testo = "Quale corriere ha avuto più consegne in ritardo %s per le spedizioni partite %s?" % (
            PREPOSIZIONE_MERCATO[mercato], quando)
        sql = ("SELECT shopify_fulfillments.tracking_company, COUNT(*) AS n " + spedizioni + partite +
               "AND " + ritardo + " > 0 GROUP BY shopify_fulfillments.tracking_company "
               "ORDER BY n DESC, shopify_fulfillments.tracking_company LIMIT 1")
        pagina, spec, unita, nomi = P_SPEDIZIONI, {"tipo": "corriere_con_piu_ritardi"}, "testo", CORRIERI
    elif tipo == 8:
        v = rng.choice([t[0] for t in mod_dati.TAGLIE])
        testo = "Quanti pezzi di taglia %s compaiono nei rimborsi emessi %s %s?" % (v, dove, quando)
        sql = ("SELECT COALESCE(SUM(shopify_refund_lines.quantity), 0) " + righe_rimborso +
               "JOIN shopify_variants ON shopify_variants.id = shopify_order_lines.variant_id " + rimborsati +
               "AND shopify_variants.title = ?")
        par, pagina, spec = par + [v], P_RESI, {"tipo": "pezzi_rimborsati_per_taglia", "valore": v}
    elif tipo == 9:
        testo = "Quanti dei pezzi che compaiono nei rimborsi emessi %s %s sono rientrati in magazzino?" % (dove, quando)
        sql = ("SELECT COALESCE(SUM(shopify_refund_lines.quantity), 0) " + righe_rimborso + rimborsati +
               "AND shopify_refund_lines.restock_type = 'return'")
        pagina, spec = P_RESI, {"tipo": "pezzi_rientrati"}
    elif tipo == 10:
        testo = "Qual è il prodotto con più pezzi nei rimborsi emessi %s %s?" % (dove, quando)
        sql = ("SELECT shopify_products.title, SUM(shopify_refund_lines.quantity) AS q " + righe_rimborso +
               "JOIN shopify_products ON shopify_products.id = shopify_order_lines.product_id " + rimborsati +
               "GROUP BY shopify_products.title ORDER BY q DESC, shopify_products.title LIMIT 1")
        pagina, spec, unita, nomi = P_RESI, {"tipo": "prodotto_piu_rimborsato"}, "testo", titoli
    elif tipo == 11:
        testo = ("Quanti dei nuovi clienti acquisiti %s %s hanno accettato di ricevere comunicazioni di marketing?"
                 % (dove, quando))
        sql = ("SELECT COUNT(*) FROM shopify_customers JOIN shopify_market_regions ON "
               "shopify_market_regions.country_code = shopify_customers.country_code JOIN shopify_markets ON "
               "shopify_markets.id = shopify_market_regions.market_id WHERE shopify_customers.created_at "
               "BETWEEN ? AND ? AND shopify_markets.name = ? AND shopify_customers.accepts_marketing = 1")
        pagina, spec = P_CLIENTI, {"tipo": "clienti_iscritti"}
    elif tipo == 12:
        luogo, par = None, [d0, d1]
        testo = "Quante varianti risultavano esaurite %s?" % a_fine
        sql = "SELECT COUNT(*) FROM wms_giacenze WHERE data_rilevazione BETWEEN ? AND ? AND quantita = 0"
        pagina, spec = P_SCORTE, {"tipo": "varianti_esaurite"}
    elif tipo == 13:
        v = rng.choice([f[1] for f in mod_dati.FORNITORI])
        luogo, par = None, [d0, d1, v]
        testo = "A quanto ammontano gli ordini emessi al fornitore %s %s?" % (v, quando)
        sql = ("SELECT ROUND(COALESCE(SUM(wms_ordini_fornitore.importo), 0), 2) FROM wms_ordini_fornitore "
               "JOIN wms_fornitori ON wms_fornitori.id = wms_ordini_fornitore.fornitore_id "
               "WHERE wms_ordini_fornitore.data_ordine BETWEEN ? AND ? AND wms_fornitori.nome = ?")
        pagina, spec, unita = P_ACQUISTI, {"tipo": "acquisti_per_fornitore", "valore": v}, "euro"
    elif tipo == 14:
        luogo, par = None, [d0, d1]
        testo = "Quanti degli ordini ai fornitori emessi %s sono arrivati dopo la data prevista?" % quando
        sql = ("SELECT COUNT(*) FROM wms_ordini_fornitore WHERE data_ordine BETWEEN ? AND ? "
               "AND data_arrivo > data_arrivo_prevista")
        pagina, spec = P_ACQUISTI, {"tipo": "ordini_fornitore_in_ritardo"}
    # richieste che nessun contratto prevede tra i propri esempi
    elif tipo == 15:
        testo = "Quanti degli ordini fatti %s %s sono stati annullati?" % (dove, quando)
        sql = ("SELECT COUNT(*) " + ordini + "WHERE shopify_orders.created_at BETWEEN ? AND ? "
               "AND shopify_markets.name = ? AND shopify_orders.cancelled_at IS NOT NULL")
        pagina, spec = P_VENDITE, {"tipo": "ordini_annullati"}
    elif tipo == 16:
        testo = "Quanti degli ordini ricevuti %s %s sono stati fatti di domenica?" % (dove, quando)
        sql = "SELECT COUNT(*) " + ordini + validi + "AND strftime('%w', shopify_orders.created_at) = '0'"
        pagina, spec = P_VENDITE, {"tipo": "ordini_di_domenica"}
    elif tipo == 17:
        testo = "Quanti ordini con la spedizione gratuita ci sono stati %s %s?" % (dove, quando)
        sql = "SELECT COUNT(*) " + ordini + validi + "AND shopify_orders.total_shipping = 0"
        pagina, spec = P_VENDITE, {"tipo": "ordini_con_spedizione_gratuita"}
    elif tipo == 18:
        testo = "A quanto ammonta l'IVA compresa negli ordini ricevuti %s %s?" % (dove, quando)
        sql = "SELECT ROUND(COALESCE(SUM(shopify_orders.total_tax), 0), 2) " + ordini + validi.rstrip()
        pagina, spec, unita = P_VENDITE, {"tipo": "iva_negli_ordini"}, "euro"
    else:
        testo = ("Quanti giorni sono passati in media tra l'ordine e la partenza dal magazzino, per le spedizioni "
                 "partite %s per le destinazioni %s?" % (quando, dove))
        sql = ("SELECT AVG(julianday(shopify_fulfillments.created_at) - julianday(shopify_orders.created_at)) " +
               spedizioni + partite.rstrip())
        pagina, spec, unita = P_SPEDIZIONI, {"tipo": "giorni_medi_di_evasione"}, "giorni"
    return testo, sql, par, pagina, spec, unita, luogo, nomi


def genera(seme=SEME_DOMANDE, viste_dal=None, viste_al=None):
    """Genera le domande del caso e-commerce. All'interno di ogni categoria le richieste sono tutte diverse."""
    rng = random.Random(seme)
    viste_dal, viste_al = viste_dal or C.VISTE_DAL, viste_al or C.VISTE_AL
    mesi_viste = semantica.mesi_tra(viste_dal, viste_al)
    catalogo = mod_dati.catalogo()
    prodotti = [p[1] for p in catalogo["prodotti"]]
    varianti = [v[2] for v in catalogo["varianti"]]
    misure = list(MISURE)
    domande, firme = [], set()

    def conta(cat):
        return sum(1 for x in domande if x["categoria"] == cat)

    def aggiungi(cat, testo, pagina, intento, misura=None, selezioni=None, attesa=None, **extra):
        firma = (cat, misura, repr(selezioni), repr(extra.get("specifica")),
                 testo if intento in ("concetto", "assente") else "")
        if firma in firme:
            return False
        firme.add(firma)
        d = {"id": "%s%03d" % (cat, 1 + conta(cat)), "categoria": cat, "testo": testo,
             "unita": MISURE[misura][1] if misura else extra.pop("unita", "testo"),
             "richiesta": dict({"intento": intento, "pagina": pagina, "misura": misura, "selezioni": selezioni},
                               **{k: v for k, v in extra.items() if v is not None})}
        if attesa:
            d["attesa"] = attesa
        domande.append(d)
        return True

    def scegli_mese():           # ogni mese riportato nelle pagine ha la stessa probabilita'
        return rng.choice(mesi_viste)

    def valore(cat, misura, tempo, luogo=None, prodotto=None, intento="dato", attesa=None, testo=None):
        if misura in SENZA_MERCATO:
            luogo = None
        if testo is None:
            testo = _frase(rng.choice(MISURE[misura][2]), misura, tempo, luogo, prodotto)
        return aggiungi(cat, testo, MISURE[misura][0], intento, misura, _selezioni(tempo, luogo, prodotto),
                        attesa=attesa)

    def riempi(cat, n, genera_una):
        k = 0
        while conta(cat) < n:
            genera_una(k)
            k += 1
            assert k < 60 * n, "impossibile generare %d richieste distinte per la categoria %s" % (n, cat)

    def mercato():
        return _mercato(rng.choice(mod_dati.NOMI_MERCATI))

    # A. Conoscenza testuale: un fatto per domanda, dalle pagine testuali e dalla prosa delle pagine con dati
    for p in testi.PAGINE:
        for f in p["fatti"]:
            testo = rng.choice(f["domande"])
            aggiungi("A", testo, p["nome"], "concetto", attesa={"risposta": f["risposta"], "chiavi": f["chiavi"]},
                     anche_nel_database=testi.ANCHE_NEL_DATABASE[testo][0] if testo in testi.ANCHE_NEL_DATABASE else None,
                     nel_glossario=True if p["nome"] == GLOSSARIO else None)
    for nome, fatti in pagine_dati.FATTI.items():
        for formulazioni, risposta, chiavi in fatti:
            testo = rng.choice(formulazioni)
            aggiungi("A", testo, nome, "concetto", attesa={"risposta": risposta, "chiavi": chiavi},
                     nel_glossario=True if testo in pagine_dati.NEL_GLOSSARIO else None)

    # B. Valore al livello riportato nel testo: tre per misura
    riempi("B", 3 * len(misure), lambda k: valore("B", misure[k % len(misure)], _mese(scegli_mese()), mercato()))

    # C. Periodo successivo alla compilazione: il mese chiuso dopo l'ultimo riportato, uno per misura
    riempi("C", len(misure), lambda k: valore("C", misure[k % len(misure)], _mese("2026-10"), mercato()))

    # D. Dettaglio piu' fine di quello del testo: due per misura
    trimestri = [t for t in ("2025-T4", "2026-T1", "2026-T2", "2026-T3")
                 if all(viste_dal <= m <= viste_al for m in semantica.mesi_del_periodo("trimestre", t))]

    def dettaglio(k):
        i = k % len(misure)
        m = misure[i]
        tipi = DETTAGLI.get(m, DETTAGLI_PREDEFINITI[m in RAPPORTI])
        tipo = tipi[(k // len(misure) + i) % len(tipi)]
        mese = _mese(scegli_mese())
        if tipo == "paese":
            valore("D", m, mese, _paese(rng.choice(PAESI_DI_DETTAGLIO)))
        elif tipo == "paese_trimestre":
            valore("D", m, _trimestre(rng.choice(trimestri)), _paese(rng.choice(PAESI_DI_DETTAGLIO)))
        elif tipo == "categoria":
            valore("D", m, mese, mercato(), _categoria(rng.choice(mod_dati.CATEGORIE)))
        elif tipo == "categoria_trimestre":
            valore("D", m, _trimestre(rng.choice(trimestri)), None, _categoria(rng.choice(mod_dati.CATEGORIE)))
        elif tipo == "prodotto":
            valore("D", m, mese, None, {"livello": "prodotto", "valore": rng.choice(prodotti)})
        elif tipo == "variante":
            valore("D", m, mese, None, {"livello": "variante", "valore": rng.choice(varianti)})
        else:
            d0, d1 = semantica.intervallo("mese", mese["valore"])
            giorno = d0.replace(day=rng.randint(1, d1.day))
            while m in SPEDIZIONI and giorno.weekday() == 6:      # la domenica il magazzino non spedisce
                giorno = d0.replace(day=rng.randint(1, d1.day))
            valore("D", m, _giorno(giorno.isoformat()), mercato())

    riempi("D", 2 * len(misure), dettaglio)

    # E, F. Aggregazione a un livello piu' alto di quello del testo
    def aggregata(cat, m, k):
        tipo = k % 3
        if m in SENZA_MERCATO or tipo == 2:      # senza mercato il testo e' gia' al totale: resta il trimestre
            valore(cat, m, _trimestre(rng.choice(trimestri)))
        elif tipo == 0:
            valore(cat, m, _trimestre(rng.choice(trimestri)), mercato())
        else:
            valore(cat, m, _mese(scegli_mese()))

    riempi("E", 2 * len(ADDITIVE), lambda k: aggregata("E", ADDITIVE[k % len(ADDITIVE)], k // len(ADDITIVE) + k))
    riempi("F", 3 * len(RAPPORTI), lambda k: aggregata("F", RAPPORTI[k % len(RAPPORTI)], k // len(RAPPORTI) + k))

    # G. Periodo anteriore a quello coperto dalle viste: uno per misura
    prima = [m for m in semantica.mesi_tra(C.DATA_INIZIO.strftime("%Y-%m"), viste_dal) if m < viste_dal]
    riempi("G", len(misure), lambda k: valore("G", misure[k % len(misure)], _mese(rng.choice(prima)), mercato()))

    # H. Periodo mancante: una domanda per misura
    for i, m in enumerate(misure):
        luogo = None if m in SENZA_MERCATO else _mercato(mod_dati.NOMI_MERCATI[i % len(mod_dati.NOMI_MERCATI)])
        aggiungi("H", _frase(MISURE[m][3], m, None, luogo), MISURE[m][0], "dato", m, _selezioni(None, luogo))

    # I. Richieste che non si esprimono come misura e livelli: elenchi, classifiche, filtri su altri attributi
    def non_esprimibile(k):
        mese = scegli_mese()
        testo, sql, par, pagina, spec, unita, luogo, nomi = _fuori_classe(
            rng, k, mese, rng.choice(mod_dati.NOMI_MERCATI), prodotti)
        aggiungi("I", testo, pagina, "fuori_classe", None, _selezioni(_mese(mese), luogo), sql_libero=sql,
                 parametri_sql=par, specifica=spec, unita=unita, candidati=nomi)

    riempi("I", 40, non_esprimibile)

    # J. Un valore e la sua spiegazione: la spiegazione si trova nella prosa della pagina
    for m, mese, mercati, modello, chiavi in IBRIDE:
        for nome in mercati:
            luogo = _mercato(nome) if nome else None
            valore("J", m, _mese(mese), luogo, intento="ibrido", attesa={"chiavi": chiavi},
                   testo=modello % {"dove": _dove(luogo)} if "%(dove)s" in modello else modello)

    # K. Una misura di stock chiesta su piu' mesi non ha un solo valore
    for m, tempo, categoria in STOCK_SU_PIU_MESI:
        valore("K", m, tempo, None, _categoria(categoria) if categoria else None)

    # M. Informazioni che nessuna fonte contiene: la risposta giusta e' dichiararlo
    for testo in ASSENTI:
        aggiungi("M", testo, "index", "assente")

    # N. Formulazioni libere, con periodi relativi alla data delle domande
    for misura, tempo, luogo, prodotto, testo in LIBERE:
        aggiungi("N", testo, MISURE[misura][0], "dato", misura, _selezioni(tempo, luogo, prodotto))

    # O. Confronti: tra i cinque mercati per un mese o un trimestre, e tra i mesi di un trimestre
    tutti_i_trimestri = ["%d-T%d" % (a, t) for a in (2024, 2025, 2026) for t in (1, 2, 3, 4)
                         if semantica.intervallo("trimestre", "%d-T%d" % (a, t))[1] <= mod_dati.STATO_COMPILAZIONE]
    for i, (m, verso, modello) in enumerate(TRA_MERCATI):
        tempo = _mese(scegli_mese()) if i % 2 == 0 else _trimestre(rng.choice(trimestri))
        testo = modello % {"quando": _quando(m, **tempo), "di_quando": _di_quando(**tempo)}
        aggiungi("O", testo, MISURE[m][0], "classifica", None, None, unita="testo", candidati=mod_dati.NOMI_MERCATI,
                 specifica={"tipo": "classifica", "tra": "mercati", "misura": m, "verso": verso, "tempo": tempo,
                            "nomi": mod_dati.NOMI_MERCATI})
    for i, (m, verso, modello) in enumerate(TRA_MESI):
        t = rng.choice(trimestri if i % 2 == 0 else tutti_i_trimestri)
        luogo = None if m in SENZA_MERCATO else (mercato() if i % 3 else None)
        testo = modello % {"trimestre": semantica.etichetta_periodo("trimestre", t), "dove": _dove(luogo)}
        nomi = [semantica.MESI_IT[int(x[5:7]) - 1] for x in semantica.mesi_del_periodo("trimestre", t)]
        aggiungi("O", " ".join(testo.split()), MISURE[m][0], "classifica", None, None, unita="testo", candidati=nomi,
                 specifica={"tipo": "classifica", "tra": "mesi", "misura": m, "verso": verso, "tempo": _trimestre(t),
                            "luogo": luogo or {"livello": LUOGO_MASSIMO}})
    return domande


def superate(domande, wiki, dati):
    """Categoria L: i valori che il testo riporta e che una modifica successiva alla compilazione ha cambiato.

    Per ogni misura di ogni pagina con dati, e per ogni mese e colonna delle sue tabelle, il valore che si ricava
    dal testo viene confrontato con quello vero alla data delle domande: dove sono diversi nasce una domanda,
    se la stessa richiesta non e' gia' tra quelle generate. La categoria e' costruita apposta su questi casi,
    che nelle altre capitano di rado: sono quelli in cui fidarsi del testo porta a un valore sbagliato.
    """
    from valutazione.ecommerce import verita
    gia = {(d["richiesta"]["misura"], repr(d["richiesta"]["selezioni"])) for d in domande
           if d["richiesta"]["intento"] in ("dato", "ibrido")}
    nuove = []
    for misura, (pagina, unita, modelli, _senza_periodo) in MISURE.items():
        for mese, colonna in sorted({cella for vista in wiki[pagina].viste.values() for cella in vista}):
            luogo = None if misura in SENZA_MERCATO else _mercato(colonna)
            sel = _selezioni(_mese(mese), luogo)
            dal_testo = verita.valore_dalla_pagina(wiki[pagina], misura, sel)
            if dal_testo is None or (misura, repr(sel)) in gia or verita.coincide(dal_testo, dati.valore(misura, sel)):
                continue
            testo = _frase(modelli[len(nuove) % len(modelli)], misura, _mese(mese), luogo)
            nuove.append({"id": "L%03d" % (len(nuove) + 1), "categoria": "L", "testo": testo, "unita": unita,
                          "richiesta": {"intento": "dato", "pagina": pagina, "misura": misura, "selezioni": sel}})
    return nuove


def senza_valore(domande, dati):
    """Domande che chiedono un rapporto il cui denominatore, nei dati, e' nullo: non hanno una risposta."""
    return [d["id"] for d in domande
            if d["richiesta"]["intento"] in ("dato", "ibrido") and d["richiesta"]["selezioni"]["tempo"] is not None
            and d["richiesta"]["misura"] in RAPPORTI and dati.valore(d["richiesta"]["misura"], d["richiesta"]["selezioni"]) is None]


def campione(domande, per_categoria, seme=1):
    """Sottoinsieme stratificato: al piu' `per_categoria` domande per categoria, scelte con un seme fisso."""
    rng = random.Random(seme)
    scelte = []
    for cat in sorted({d["categoria"] for d in domande}):
        gruppo = [d for d in domande if d["categoria"] == cat]
        rng.shuffle(gruppo)
        scelte += sorted(gruppo[:per_categoria], key=lambda d: d["id"])
    return scelte

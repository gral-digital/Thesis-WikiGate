"""Prova con un modello linguistico sul caso e-commerce: il modello usa gli strumenti sulla wiki e sul database.

Uso, dalla radice del repository:

    python3 -m valutazione.ecommerce.pilota
    python3 -m valutazione.ecommerce.pilota --fornitore anthropic --modelli claude-haiku-5-5 --etichetta completa
    python3 -m valutazione.ecommerce.pilota --fornitore anthropic --modelli claude-haiku-5-5 --etichetta completa --conferma
    python3 -m valutazione.ecommerce.pilota --fornitore anthropic --etichetta completa --rivaluta

La prima riga prova tutto il percorso senza rete, con un modello simulato. La
seconda stampa il piano (conversazioni previste, stima dei token e del costo) e
non chiama nessun modello. Soltanto con `--conferma` vengono eseguite le
chiamate a pagamento: servono il pacchetto `anthropic` e credenziali valide
nell'ambiente di chi lancia il comando. L'ultima ricalcola giudizi e riepilogo
dalle conversazioni gia' scritte, senza chiamare modelli. Con `--per-categoria`
si prova su un campione delle domande.

Per ogni domanda si apre una conversazione nuova. Il modello riceve le
istruzioni, l'indice della wiki o lo schema del database secondo la
configurazione, e gli strumenti; a ogni passo sceglie da se' quale strumento
chiamare e conclude chiamando `rispondi`. Il programma esegue gli strumenti sul
database e sulla wiki del reparto e-commerce, registra ogni passo e valuta la risposta
in modo automatico, confrontandola con i valori veri di `verita`.

Le configurazioni a confronto hanno tutte la wiki e il database: la proposta e'
un'architettura in cui il testo e i dati stanno insieme, e non si confronta con
il solo database, che non ha la prosa. Cambia il criterio con cui si decide
quando scendere nei dati, e chi lo applica.

Con il contratto, il criterio e' applicato dallo strumento `risolvi`; il modello
riceve le stesse istruzioni e gli stessi strumenti in tutte e non sa quale
criterio e' in uso:
- proposta: dal testo se il valore si ricava dalle tabelle della pagina e il
  registro delle modifiche non segnala cambiamenti; altrimenti dal database;
- contratto_per_eta: dal testo soltanto i mesi gia' consolidati alla
  compilazione, senza registro delle modifiche;
- contratto_discesa_sempre: sempre dal database;
- contratto_senza_freschezza: dal testo ogni volta che il valore c'e', senza
  alcun controllo.

Senza contratto, il criterio e' una regola scritta nelle istruzioni e la query
la scrive il modello:
- router: decide dalla sola domanda; i valori sempre dal database, le
  spiegazioni dalle pagine;
- regola_per_eta: dal testo, tranne che per i mesi piu' recenti, ancora
  provvisori, e per cio' che le tabelle non riportano;
- a_giudizio: nessuna regola, sceglie il modello.

All'estremo opposto:
- solo_testo: non scende mai; ha le pagine con le tabelle e non il database.

Con `--configurazioni` si sceglie un sottoinsieme, oppure si chiede il solo
database, che resta fuori dal confronto. A parita' di interpretazione della
domanda i criteri applicati dallo strumento si confrontano anche senza modello:
lo fa `prepara`, che ne riporta errori, discese e query.

Ogni risposta deve essere attribuibile al modello in prova: non si usa un
modello di riserva, e un rifiuto viene contato come risposta mancata.

I risultati sono scritti una conversazione per riga in
`risultati/ecommerce/pilota_<fornitore>[_<etichetta>].jsonl`, e il riepilogo nel
file `..._riepilogo.json` accanto. Rilanciando lo stesso comando si riprende da
dove ci si era fermati: le conversazioni gia' fatte con le stesse istruzioni e
gli stessi strumenti non vengono ripetute. L'impronta che lo stabilisce non
comprende le pagine della wiki ne' i dati: se cambiano, la prova va scritta in
un file nuovo, con un'altra etichetta.
"""
import argparse
import ast
import collections
import concurrent.futures
import hashlib
import itertools
import json
import os
import re
import statistics
import sys
import threading
import time

RADICE =os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(RADICE, "src"))
sys.path.insert(0, RADICE)

from kbwiki import contratto as mod_contratto, risolutore as mod_risolutore, semantica  # noqa: E402
from kbwiki import strumenti as mod_strumenti, yamlmin  # noqa: E402
from kbwiki.ecommerce import dati as mod_dati  # noqa: E402

from valutazione import costi  # noqa: E402
from valutazione.ecommerce import domande as mod_domande, prepara as mod_prepara, verita  # noqa: E402

# il modello della prova eseguita; con --modelli se ne possono indicare altri (per esempio claude-opus-5-5, che a
# parita' di token costa circa quaranta volte tanto)
MODELLI = ["claude-haiku-5-5"]
# Criteri di discesa a confronto nella prova completa: quattro applicati dallo strumento, con il contratto, tre
# dal modello, senza contratto, e il solo testo. Il solo database si puo' chiedere con --configurazioni
CONFIGURAZIONI = ["proposta", "contratto_per_eta", "contratto_discesa_sempre", "contratto_senza_freschezza",
                  "router", "regola_per_eta", "a_giudizio", "solo_testo"]
ALTRE = ["solo_database"]
TUTTE = CONFIGURAZIONI + ALTRE
# configurazioni che usano il contratto: opzioni del risolutore, cioe' il criterio con cui `risolvi` scende
CRITERI = {"proposta": {}, "contratto_per_eta": {"freschezza": "eta"},
           "contratto_discesa_sempre": {"risposta_dal_testo": False, "freschezza": None},
           "contratto_senza_freschezza": {"freschezza": None}}
ETICHETTE = {
    "proposta": "Proposta: contratto, discesa se il testo non basta o è superato",
    "contratto_discesa_sempre": "Contratto, discesa sempre",
    "contratto_per_eta": "Contratto, discesa per età del periodo",
    "contratto_senza_freschezza": "Contratto, senza controllo di freschezza",
    "router": "Senza contratto, router dalla domanda: i valori sempre dal database",
    "regola_per_eta": "Senza contratto, regola per età del periodo",
    "a_giudizio": "Senza contratto, a giudizio del modello",
    "solo_testo": "Solo testo: non scende mai",
    "solo_database": "Solo database (fuori confronto)",
}
SFORZO = "medium"       # impostato in modo esplicito e uguale per tutti i modelli
MAX_TOKEN = 16000
MAX_TURNI = 10
TETTO_DOLLARI = 5.0     # oltre questa spesa indicativa non si aprono nuove conversazioni
# dollari per milione di token (ingresso, uscita), dal listino: servono soltanto alla stima indicativa della spesa
PREZZI = {"claude-opus-5-5": (4.00, 20.00), "claude-sonnet-5-5": (2.00, 10.00), "claude-haiku-5-5": (0.10, 0.50)}
SCRITTURA_CACHE = 1.25  # rispetto al prezzo dei token in ingresso
LETTURA_CACHE = {"claude-opus-5-5": 0.05, "claude-sonnet-5-5": 0.05, "claude-haiku-5-5": 0.10}
GLOSSARIO = mod_domande.GLOSSARIO   # pagina con le definizioni degli indicatori
GIORNI_IT = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
GIORNI_PROVVISORI = 90        # «gli ultimi tre mesi», come dicono le linee guida per la reportistica del reparto

# --------------------------------------------------------------------- istruzioni

COMUNI = """Sei l'assistente del reparto e-commerce di Velaluna, un brand di abbigliamento che vende online in Europa dal proprio negozio Shopify. Rispondi alle domande dei colleghi del reparto usando soltanto gli strumenti a disposizione: non usare conoscenze tue e non inventare valori.

Oggi è %(oggi)s.%(dati_al)s

Come rispondere
- Quando hai ciò che serve, chiama lo strumento `rispondi`: è l'unico modo di concludere, e va chiamato una sola volta.
- Se la domanda non indica un'informazione necessaria per rispondere, per esempio il periodo, non sceglierla tu in silenzio: chiedi un chiarimento con `rispondi` (tipo `chiarimento`). Puoi usare un valore predefinito soltanto se una fonte lo dichiara: in quel caso riportalo in `periodo_assunto` e in `assunzioni`.
- Se le fonti a disposizione non contengono la risposta, usa il tipo `impossibile`.
- Per i calcoli usa lo strumento `calcola`: non fare i conti a mente.
- Nei valori numerici i conteggi sono numeri interi; gli importi sono in euro con due decimali; tassi, quote e percentuali sono in percento con due decimali (7,25%% si scrive 7.25); i tempi medi sono in giorni con due decimali; le altre medie, come i pezzi per ordine, hanno due decimali.
- Se la domanda chiede quale mercato, mese, prodotto o corriere, comincia la risposta con quel nome.
- Indica la fonte del valore e la data a cui è aggiornato.
"""

PARTI = {
    "proposta": """
Knowledge base
La knowledge base è una wiki. L'indice è riportato qui sotto; le pagine si leggono con `leggi_pagina`. Le pagine testuali contengono regole, procedure e spiegazioni. Le pagine con sezione dati hanno nel frontmatter un contratto che descrive i dati collegati: per queste segui la procedura «Discesa nei dati».

%(indice)s

Procedura «Discesa nei dati»
%(skill)s

Negli strumenti di questa conversazione tutti gli argomenti sono obbligatori: dove la procedura dice di omettere un argomento, passa `null`.
""",
    "a_giudizio": """
Knowledge base
Hai due fonti. La prima è una wiki: l'indice è riportato qui sotto e le pagine si leggono con `leggi_pagina`. Alcune pagine riportano in fondo tabelle di valori di sintesi, calcolati alla data di compilazione indicata nella pagina. La seconda è il database dei report del reparto, caricato ogni notte da Shopify e dal gestionale di magazzino, che puoi interrogare in sola lettura con `esegui_query` (SQLite); lo schema è riportato qui sotto. Scegli tu, domanda per domanda, quale fonte usare.

%(indice)s

Schema del database
%(ddl)s

Definizioni degli indicatori
%(dizionario)s
""",
    "regola_per_eta": """
Knowledge base
Hai due fonti. La prima è una wiki: l'indice è riportato qui sotto e le pagine si leggono con `leggi_pagina`. Alcune pagine riportano in fondo tabelle di valori di sintesi, calcolati alla data di compilazione indicata nella pagina. La seconda è il database dei report del reparto, caricato ogni notte da Shopify e dal gestionale di magazzino, che puoi interrogare in sola lettura con `esegui_query` (SQLite); lo schema è riportato qui sotto.

%(indice)s

Schema del database
%(ddl)s

Definizioni degli indicatori
%(dizionario)s

Procedura
1. Scegli dall'indice la pagina che riguarda la domanda e leggila. Quando calcoli un valore dal database segui le definizioni degli indicatori riportate qui sopra.
2. Se la domanda chiede una regola, una procedura o una spiegazione, rispondi dal testo delle pagine.
3. Se chiede un valore riportato nelle tabelle di una pagina, guarda la data di compilazione. I dati degli ultimi tre mesi prima di quella data sono provvisori e possono essere cambiati: per quei mesi calcola il valore dal database. I mesi precedenti sono consolidati: per quelli rispondi con il valore delle tabelle, senza interrogare il database.
4. Per periodi, luoghi o dettagli che le tabelle non riportano, interroga il database. Prima di filtrare per un nome, controlla con una query come è scritto.
5. Un rapporto (un tasso, una quota, una media) si calcola dividendo le somme di numeratore e denominatore sul periodo e sul luogo richiesti, non facendo la media dei valori delle tabelle.
6. Una grandezza rilevata a fine mese, come le giacenze, non si somma tra mesi diversi.
""",
    "router": """
Knowledge base
Hai due fonti. La prima è una wiki: l'indice è riportato qui sotto e le pagine si leggono con `leggi_pagina`. Alcune pagine riportano in fondo tabelle di valori di sintesi, calcolati alla data di compilazione indicata nella pagina. La seconda è il database dei report del reparto, caricato ogni notte da Shopify e dal gestionale di magazzino, che puoi interrogare in sola lettura con `esegui_query` (SQLite); lo schema è riportato qui sotto.

%(indice)s

Schema del database
%(ddl)s

Definizioni degli indicatori
%(dizionario)s

Procedura
Decidi dalla sola domanda quale fonte usare, prima di consultarla.
1. Se chiede una definizione, una regola, una procedura o una spiegazione, scegli dall'indice la pagina che la riguarda, leggila e rispondi dal testo.
2. Se chiede un valore riferito a un periodo, a un luogo o a un prodotto, calcolalo sempre dal database, anche se una pagina lo riporta nelle sue tabelle: i valori del testo sono fermi alla data di compilazione. Segui le definizioni degli indicatori riportate qui sopra. Prima di filtrare per un nome, controlla con una query come è scritto.
3. Se chiede un valore e la sua spiegazione, consulta entrambe le fonti.
4. Un rapporto (un tasso, una quota, una media) si calcola dividendo le somme di numeratore e denominatore sul periodo e sul luogo richiesti.
5. Una grandezza rilevata a fine mese, come le giacenze, non si somma tra mesi diversi.
""",
    "solo_database": """
Knowledge base
Hai a disposizione il database dei report del reparto, caricato ogni notte da Shopify e dal gestionale di magazzino, che puoi interrogare in sola lettura con `esegui_query` (SQLite). Lo schema e le definizioni degli indicatori sono riportati qui sotto.

Schema del database
%(ddl)s

Definizioni degli indicatori
%(dizionario)s
""",
    "solo_testo": """
Knowledge base
La knowledge base è una wiki. L'indice è riportato qui sotto; le pagine si leggono con `leggi_pagina`. Alcune pagine riportano in fondo tabelle di valori di sintesi, calcolati alla data di compilazione indicata nella pagina. Non hai accesso al database.

%(indice)s
""",
}


def _leggi(*parti):
    with open(os.path.join(*parti), encoding="utf-8") as f:
        return f.read()


def sistema(configurazione, p):
    """Istruzioni di sistema della configurazione: uguali per tutte le domande, cosi' da poter essere riusate."""
    skill = _leggi(RADICE, "skill", "discesa-nei-dati", "SKILL.md")
    skill = skill.split("\n---\n", 1)[1].strip() if skill.startswith("---\n") else skill
    skill = re.sub(r"\A# .*\n+", "", skill)       # il titolo e' gia' nella riga che introduce la procedura
    def data(g):
        return "%d %s %d" % (g.day, semantica.MESI_IT[g.month - 1], g.year)
    oggi = p["oggi"]
    testo = COMUNI % {
        "oggi": "%s %s" % (GIORNI_IT[oggi.weekday()], data(oggi)),
        "dati_al": "" if configurazione == "solo_testo" else (
            " Il database viene caricato ogni notte: contiene ciò che è stato registrato fino al %s." % data(p["dati_al"]))}
    dizionario = re.sub(r"\A# .*\n+", "", p["wiki"][GLOSSARIO].corpo.strip())
    return testo + PARTI["proposta" if configurazione in CRITERI else configurazione] % {
        "indice": p["wiki"]["index"].corpo.strip(), "skill": skill, "ddl": mod_dati.schema_ddl(),
        "dizionario": dizionario}


def schema_di(p):
    return semantica.Schema(p["wiki"]["schema"].frontmatter)


# ---------------------------------------------------------------------- strumenti

def _selezione(livelli, descrizione):
    return {"anyOf": [{"type": "null"},
                      {"type": "object", "additionalProperties": False, "required": ["livello", "valore"],
                       "properties": {"livello": {"type": "string", "enum": livelli},
                                      "valore": {"type": "string"}}}],
            "description": descrizione}


def _strumento(nome, descrizione, proprieta):
    return {"name": nome, "description": descrizione, "strict": True,
            "input_schema": {"type": "object", "additionalProperties": False, "required": list(proprieta),
                             "properties": proprieta}}


def definizioni(configurazione, schema):
    """Definizioni degli strumenti per l'API. Gli schemi sono rigorosi: gli argomenti rispettano sempre la forma."""
    g = schema.gerarchie
    leggi_con_parti = _strumento(
        "leggi_pagina",
        "Legge una pagina della wiki. Con parte = frontmatter restituisce il solo frontmatter, che nelle pagine con "
        "sezione dati contiene il contratto; con parte = prosa il testo senza le tabelle dei dati di sintesi; con "
        "parte = completa tutta la pagina.",
        {"pagina": {"type": "string", "description": "Nome della pagina come nell'indice, senza parentesi"},
         "parte": {"type": "string", "enum": ["frontmatter", "prosa", "completa"]}})
    leggi = _strumento(
        "leggi_pagina", "Legge una pagina della wiki, comprese le eventuali tabelle dei dati di sintesi.",
        {"pagina": {"type": "string", "description": "Nome della pagina come nell'indice, senza parentesi"}})
    risolvi = _strumento(
        "risolvi",
        "Restituisce il valore di una misura dichiarata nel contratto di una pagina con sezione dati. Stabilisce da "
        "sé se il valore si ricava dalle tabelle della pagina o va letto dal database, e restituisce esito, valore, "
        "fonte, data di aggiornamento ed eventuali assunzioni. Tassi e quote sono restituiti come frazione (0.0725 "
        "significa 7,25%); le medie, come un tempo medio o un importo medio, nell'unità della misura. Se un "
        "periodo, un luogo o un prodotto non sono riconosciuti restituisce un errore con i valori ammessi.",
        {"pagina": {"type": "string", "description": "Nome della pagina con sezione dati"},
         "misura": {"type": "string", "description": "Nome di una misura dichiarata nel contratto della pagina"},
         "tempo": _selezione(g["tempo"], "Periodo richiesto: giorno AAAA-MM-GG, mese AAAA-MM, trimestre AAAA-Tn, "
                                         "anno AAAA. null se la domanda non indica il periodo."),
         "luogo": _selezione(g["luogo"], "Paese o mercato richiesto, con il nome scritto come nella wiki. null "
                                         "per tutti i mercati."),
         "prodotto": _selezione(g["prodotto"], "Categoria, prodotto o variante richiesti: per la variante il codice "
                                               "SKU. null per tutti i prodotti.")})
    query = _strumento(
        "esegui_query",
        "Esegue sul database una sola istruzione SELECT (SQLite) in sola lettura e restituisce le righe, al massimo 200.",
        {"sql": {"type": "string"}})
    descrivi = _strumento("descrivi_tabella", "Restituisce le colonne e i tipi di una tabella del database.",
                          {"tabella": {"type": "string"}})
    calcolo = _strumento(
        "calcola",
        "Calcola un'espressione aritmetica con numeri, + - * / e parentesi, per esempio (1250.50 + 980.25) / 37. "
        "I decimali si scrivono con il punto. Non legge alcuna fonte.",
        {"espressione": {"type": "string"}})
    rispondi = _strumento(
        "rispondi",
        "Conclude la conversazione con la risposta per il collega. Va chiamato una sola volta, alla fine.",
        {"tipo": {"type": "string", "enum": ["risposta", "chiarimento", "impossibile"],
                  "description": "risposta: hai risposto alla domanda; chiarimento: chiedi un'informazione che manca; "
                                 "impossibile: le fonti a disposizione non contengono la risposta"},
         "risposta": {"type": "string", "description": "Risposta breve in italiano, una o due frasi; oppure la "
                                                       "domanda di chiarimento"},
         "valore": {"anyOf": [{"type": "number"}, {"type": "null"}],
                    "description": "Il numero richiesto, se la domanda chiede un numero; altrimenti null"},
         "unita": {"type": "string", "enum": ["numero", "euro", "percento", "giorni", "nessuna"],
                   "description": "Unità del valore; numero anche per le medie che non sono euro, percento o giorni"},
         "fonte": {"type": "string", "enum": ["testo", "database", "testo_e_database", "nessuna"]},
         "aggiornato_al": {"type": "string", "description": "Data AAAA-MM-GG a cui è aggiornato il valore; stringa "
                                                            "vuota se non c'è un valore"},
         "periodo_assunto": {"type": "string", "description": "Periodo usato quando la domanda non lo indicava: "
                                                              "AAAA-MM per un mese, AAAA-Tn per un trimestre, AAAA "
                                                              "per un anno, tutto per l'intero periodo dei dati; "
                                                              "stringa vuota altrimenti"},
         "assunzioni": {"type": "string", "description": "Assunzioni fatte per rispondere; stringa vuota se nessuna"},
         "pagine": {"type": "array", "items": {"type": "string"}, "description": "Pagine della wiki usate"}})
    if configurazione in CRITERI:        # con il contratto: gli stessi strumenti, qualunque sia il criterio
        return [leggi_con_parti, risolvi, query, descrivi, calcolo, rispondi]
    return {"router": [leggi, query, descrivi, calcolo, rispondi],
            "regola_per_eta": [leggi, query, descrivi, calcolo, rispondi],
            "a_giudizio": [leggi, query, descrivi, calcolo, rispondi],
            "solo_database": [query, calcolo, rispondi],
            "solo_testo": [leggi, calcolo, rispondi]}[configurazione]


def calcola(espressione):
    """Valore di un'espressione aritmetica: numeri, le quattro operazioni e le parentesi. E' uguale per tutte le
    configurazioni, perche' un errore di calcolo non passi per una differenza tra le fonti."""
    def valore(nodo):
        if isinstance(nodo, ast.Expression):
            return valore(nodo.body)
        if isinstance(nodo, ast.Constant) and isinstance(nodo.value, (int, float)) and not isinstance(nodo.value, bool):
            return nodo.value
        if isinstance(nodo, ast.Num):                       # Python 3.7
            return nodo.n
        if isinstance(nodo, ast.UnaryOp) and isinstance(nodo.op, (ast.USub, ast.UAdd)):
            return -valore(nodo.operand) if isinstance(nodo.op, ast.USub) else valore(nodo.operand)
        if isinstance(nodo, ast.BinOp) and isinstance(nodo.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            a, b = valore(nodo.left), valore(nodo.right)
            if isinstance(nodo.op, ast.Add):
                return a + b
            if isinstance(nodo.op, ast.Sub):
                return a - b
            return a * b if isinstance(nodo.op, ast.Mult) else a / b
        raise ValueError("ammessi soltanto numeri, + - * / e parentesi")
    try:
        if len(espressione) > 2000:
            raise ValueError("espressione troppo lunga")
        return {"risultato": valore(ast.parse(espressione.strip(), mode="eval"))}
    except ZeroDivisionError:
        return {"errore": "divisione per zero"}
    except (ValueError, SyntaxError, RecursionError) as e:
        return {"errore": "espressione non valida: %s" % e}


class Banco:
    """Esegue gli strumenti di una configurazione sulla wiki e sul database del reparto.

    La connessione al database appartiene al filo di esecuzione che crea il banco. Il controllo di freschezza
    eseguito per un caricamento viene riusato dalle domande successive, come nel sistema in esercizio.
    """

    def __init__(self, p, configurazione):
        self.configurazione = configurazione
        opzioni = mod_risolutore.Opzioni(**CRITERI[configurazione]) if configurazione in CRITERI else None
        self.strumenti = mod_strumenti.Strumenti(p["cartella_wiki"], p["db_t1"], oggi=p["oggi"], opzioni=opzioni)
        self.pagine = self.strumenti.pagine
        self.schema = self.strumenti.risolutore.schema
        self.ammessi = {s["name"] for s in definizioni(configurazione, self.schema)} - {"rispondi"}

    @staticmethod
    def _sel(s):
        if not s:
            return None
        return {"livello": s.get("livello"), "valore": s.get("valore")} if s.get("valore") else {"livello": s.get("livello")}

    def _senza_contratto(self, nome):
        if nome not in self.pagine:
            return {"errore": "pagina inesistente; pagine disponibili: %s" % ", ".join(sorted(self.pagine))}
        pag = self.pagine[nome]
        fm = {k: v for k, v in pag.frontmatter.items() if k != "contratto"}
        return {"pagina": nome, "testo": "---\n%s\n---\n\n%s" % (yamlmin.scrivi(fm), pag.corpo)}

    def esegui(self, nome, a):
        if nome not in self.ammessi:
            return {"errore": "strumento non disponibile: %s" % nome}
        try:
            if nome == "leggi_pagina":
                if self.configurazione in CRITERI:
                    return self.strumenti.leggi_pagina(a["pagina"], a.get("parte") or "completa")
                return self._senza_contratto(a["pagina"])
            if nome == "risolvi":
                return self.strumenti.risolvi(a["pagina"], a["misura"], self._sel(a.get("tempo")),
                                              self._sel(a.get("luogo")), self._sel(a.get("prodotto")))
            if nome == "esegui_query":
                return self.strumenti.esegui_query(a["sql"])
            if nome == "calcola":
                return calcola(a["espressione"])
            return self.strumenti.descrivi_tabella(a["tabella"])
        except (KeyError, TypeError, AttributeError) as e:
            return {"errore": "argomenti non validi: %s" % e}


def contenuto(nome, risultato):
    """Testo restituito al modello: le pagine cosi' come sono scritte, gli altri risultati in JSON."""
    if nome == "leggi_pagina" and "testo" in risultato:
        return risultato["testo"]
    return json.dumps(risultato, ensure_ascii=False, default=str)


# ---------------------------------------------------------------------- fornitori

class Blocco:
    """Blocco di contenuto del modello simulato, con gli stessi attributi di quelli restituiti dall'SDK."""

    def __init__(self, type, **campi):
        self.type = type
        self.__dict__.update(campi)

    def to_dict(self):
        return dict(self.__dict__)


class Risposta:
    def __init__(self, content, stop_reason, uso):
        self.content, self.stop_reason, self.usage = content, stop_reason, uso


class UsoSimulato:
    def __init__(self, ingresso, uscita, scritti=0, letti=0):
        self.input_tokens, self.output_tokens = ingresso, uscita
        self.cache_creation_input_tokens, self.cache_read_input_tokens = scritti, letti


class Anthropic:
    """Chiamate all'API con l'SDK ufficiale. Il ciclo con gli strumenti e' scritto a mano perche' ogni passo va
    registrato e perche' lo stesso ciclo deve funzionare con il modello simulato."""

    nome = "anthropic"

    @staticmethod
    def manca():
        """Che cosa manca per poter chiamare il servizio, oppure None. Non invia nulla."""
        try:
            import anthropic
        except ImportError:
            return "manca il pacchetto `anthropic`; si installa con `python3 -m pip install anthropic`."
        client = anthropic.Anthropic()
        if not (getattr(client, "api_key", None) or getattr(client, "auth_token", None)):
            return ("credenziali non trovate. La chiave va impostata nel proprio terminale, per esempio con "
                    "`export ANTHROPIC_API_KEY=...`, prima di ripetere il comando.")
        return None

    def __init__(self, sforzo=SFORZO, client=None):
        import anthropic  # importato qui: non serve alla prova senza rete
        self.sdk = anthropic
        self.client = client or anthropic.Anthropic(max_retries=6)   # le credenziali vengono dall'ambiente
        self.sforzo = sforzo

    def crea(self, modello, testo_sistema, strumenti, messaggi, contesto=None):
        ultimo = None
        for tentativo in range(4):      # oltre ai tentativi che l'SDK ripete da se'
            try:
                return self.client.messages.create(
                    model=modello,
                    max_tokens=MAX_TOKEN,
                    # istruzioni e strumenti sono uguali per tutte le domande di una configurazione:
                    # il punto di cache alla fine delle istruzioni li fa rileggere a costo ridotto
                    system=[{"type": "text", "text": testo_sistema, "cache_control": {"type": "ephemeral"}}],
                    tools=strumenti,
                    messages=messaggi,
                    output_config={"effort": self.sforzo},
                )
            except self.sdk.RateLimitError as e:
                ultimo = e
                try:
                    attesa = float(e.response.headers.get("retry-after", "30"))
                except (TypeError, ValueError):
                    attesa = 30.0
            except self.sdk.APIStatusError as e:
                if e.status_code < 500:
                    raise          # richiesta non valida o credenziali mancanti: va corretta, non ripetuta
                ultimo, attesa = e, 15.0 * (tentativo + 1)
            except self.sdk.APIConnectionError as e:
                ultimo, attesa = e, 15.0 * (tentativo + 1)
            time.sleep(min(attesa, 120.0))
        raise ultimo


def _sql_misura(banco, pagina, misura, selezioni):
    c = mod_contratto.normalizza(banco.pagine[pagina].frontmatter, banco.schema)
    sql, par = semantica.sql_misura(banco.schema, c["misure_sql"], misura, selezioni)
    return costi._sql_con_valori(sql, par)


def _sql_di_riferimento(d, banco):
    r = d["richiesta"]
    if r["intento"] == "fuori_classe":
        return costi._sql_con_valori(r["sql_libero"], r["parametri_sql"])
    return _sql_misura(banco, r["pagina"], r["misura"], r["selezioni"])


def _in_unita(valore, unita):
    if valore is None or isinstance(valore, str):
        return None
    if unita == "percento":
        return round(100.0 * valore, 2)
    if unita in ("euro", "giorni", "media"):
        return round(valore, 2)
    return int(round(valore))


class Simulato:
    """Modello simulato, per provare il programma senza rete e stimare le chiamate.

    In ogni configurazione segue la condotta migliore che le sue fonti consentono, con l'interpretazione di
    riferimento: non contiene alcuna ipotesi su quale configurazione sbagli. Con la wiki e il database senza
    contratto risponde dal testo soltanto per i mesi ormai consolidati e verifica sul database gli altri; con
    la sola wiki non puo' verificare e risponde dal testo. I numeri che produce servono a provare il programma
    e a stimare l'ordine di grandezza delle chiamate: non sono una misura di alcun modello.
    """

    nome = "simulato"
    sforzo = None

    def __init__(self, sforzo=None):
        self.numeri = itertools.count(1)
        self.prefissi, self.serratura = set(), threading.Lock()

    def _usa(self, nome, **argomenti):
        # sigla di lunghezza fissa: la stima dei token non deve dipendere dall'ordine delle chiamate
        return Blocco("tool_use", id="sim_%08d" % next(self.numeri), name=nome, input=argomenti)

    def _rispondi(self, **campi):
        base = {"tipo": "risposta", "risposta": "", "valore": None, "unita": "nessuna", "fonte": "nessuna",
                "aggiornato_al": "", "periodo_assunto": "", "assunzioni": "", "pagine": []}
        base.update(campi)
        return self._usa("rispondi", **base)

    @staticmethod
    def _risultati(messaggi):
        """Risultati degli strumenti gia' ricevuti, nell'ordine: [(nome, risultato)]."""
        nomi, out = {}, []
        for m in messaggi:
            if m["role"] == "assistant":
                for b in m["content"]:
                    if b.type == "tool_use":
                        nomi[b.id] = b.name
            elif isinstance(m["content"], list):
                for b in m["content"]:
                    if b.get("type") == "tool_result":
                        try:
                            risultato = json.loads(b["content"])
                        except ValueError:
                            risultato = {"testo": b["content"]}     # una pagina, restituita come testo
                        out.append((nomi.get(b["tool_use_id"]), risultato))
        return out

    @staticmethod
    def _testo(contenuto_messaggio):
        if isinstance(contenuto_messaggio, str):
            return contenuto_messaggio
        return json.dumps([b if isinstance(b, dict) else b.to_dict() for b in contenuto_messaggio], ensure_ascii=False)

    def crea(self, modello, testo_sistema, strumenti, messaggi, contesto=None):
        d, banco, cfg = contesto["domanda"], contesto["banco"], contesto["configurazione"]
        blocchi = self._passo(d, banco, cfg, self._risultati(messaggi), contesto)
        blocchi = blocchi if isinstance(blocchi, list) else [blocchi]
        # stima dei token: quattro caratteri per token; istruzioni e strumenti si contano come letti dalla cache
        # dalla seconda chiamata in poi, come avviene con il punto di cache messo dal fornitore reale
        prefisso = costi.tok(testo_sistema) + costi.tok(json.dumps(strumenti, ensure_ascii=False))
        resto = sum(costi.tok(self._testo(m["content"])) for m in messaggi)
        with self.serratura:
            nuovo = (modello, testo_sistema) not in self.prefissi
            self.prefissi.add((modello, testo_sistema))
        uso = UsoSimulato(resto, sum(costi.tok(json.dumps(b.input, ensure_ascii=False)) for b in blocchi),
                          prefisso if nuovo else 0, 0 if nuovo else prefisso)
        return Risposta(blocchi, "tool_use", uso)

    def _passo(self, d, banco, cfg, fatti, contesto):
        r, n = d["richiesta"], len(fatti)
        pagina, unita = r["pagina"], d["unita"]
        sel = r["selezioni"]
        oggi = contesto["oggi"].isoformat()
        ultimo = fatti[-1][1] if fatti else None
        if r["intento"] == "assente":
            return self._rispondi(tipo="impossibile", risposta="Le fonti a disposizione non contengono questa informazione.")
        if r["intento"] == "classifica":
            return self._passo_classifica(d, banco, cfg, fatti, oggi)
        if cfg == "router":
            return self._passo_router(d, banco, fatti, oggi)
        if cfg == "solo_database":
            if r["intento"] == "concetto":
                if r.get("nel_glossario"):       # la risposta e' nelle definizioni date con le istruzioni
                    return self._rispondi(risposta=d["attesa"]["risposta"], fonte="testo")
                if not r.get("anche_nel_database"):
                    return self._rispondi(tipo="impossibile", risposta="Il database non contiene questa informazione.")
                if n == 0:       # una risposta testuale che si legge anche nelle anagrafiche del database
                    return self._usa("esegui_query", sql=r["anche_nel_database"])
                return self._rispondi(risposta=d["attesa"]["risposta"], fonte="database", aggiornato_al=oggi)
            if sel["tempo"] is None or self._stock_su_piu_mesi(d):
                return self._rispondi(tipo="chiarimento", risposta="A quale periodo ti riferisci?")
            if n == 0:
                return self._usa("esegui_query", sql=_sql_di_riferimento(d, banco))
            return self._da_righe(d, ultimo, oggi, [])
        if n == 0:   # tutte le altre configurazioni leggono per prima cosa la pagina
            if cfg in CRITERI:
                parte = "frontmatter" if (banco.pagine[pagina].ha_dati and r["intento"] != "concetto") else (
                    "prosa" if banco.pagine[pagina].ha_dati else "completa")
                return self._usa("leggi_pagina", pagina=pagina, parte=parte)
            return self._usa("leggi_pagina", pagina=pagina)
        if r["intento"] == "concetto":
            return self._rispondi(risposta=d["attesa"]["risposta"], fonte="testo", pagine=[pagina])
        if cfg in CRITERI:
            return self._passo_proposta(d, banco, fatti, oggi)
        # pagine senza contratto: dal testo i mesi consolidati; gli altri, se c'e' un database, si verificano li'
        if sel["tempo"] is None or self._stock_su_piu_mesi(d):
            return self._rispondi(tipo="chiarimento", risposta="A quale periodo ti riferisci?", pagine=[pagina])
        dal_testo = None if r["intento"] == "fuori_classe" else verita.valore_dalla_pagina(
            banco.pagine[pagina], r["misura"], sel)
        if dal_testo is not None and cfg != "solo_testo" and self._provvisorio(sel["tempo"], banco.pagine[pagina]):
            dal_testo = None
        if dal_testo is not None:
            return self._rispondi(risposta=self._frase(d, _in_unita(dal_testo, unita)), valore=_in_unita(dal_testo, unita),
                                  unita=unita, fonte="testo", pagine=[pagina],
                                  aggiornato_al=str(banco.pagine[pagina].frontmatter.get("compilata_il", "")))
        if cfg == "solo_testo":
            return self._rispondi(tipo="impossibile", risposta="La pagina non riporta questo valore.", pagine=[pagina])
        if n == 1:
            return self._usa("esegui_query", sql=_sql_di_riferimento(d, banco))
        return self._da_righe(d, ultimo, oggi, [pagina])

    @staticmethod
    def _arg(s, massimo=None):
        """Selezione nella forma degli argomenti di `risolvi`: null per il livello massimo."""
        if s is None or s.get("livello") == massimo:
            return None
        return {"livello": s["livello"], "valore": s.get("valore", "")}

    def _passo_classifica(self, d, banco, cfg, fatti, oggi):
        """Un confronto: un valore per ciascun candidato, chiesti tutti nello stesso passo, poi la scelta."""
        r, pagina = d["richiesta"], d["richiesta"]["pagina"]
        spec, pag = r["specifica"], banco.pagine[pagina]
        componenti = verita.candidati(spec)                  # {nome: selezioni}

        def scelto(valori):
            valori = {n: v for n, v in valori.items() if v is not None}
            estremo = (max if spec["verso"] == "massimo" else min)(valori.values())
            return "È %s." % next(n for n in componenti if n in valori and verita.coincide(valori[n], estremo))

        senza_pagine = cfg in ("solo_database", "router")       # vanno al database senza leggere la pagina
        if not senza_pagine and not fatti:
            return self._usa("leggi_pagina", pagina=pagina, parte="frontmatter") if cfg in CRITERI else (
                self._usa("leggi_pagina", pagina=pagina))
        if cfg in CRITERI:
            esiti = [x for nome, x in fatti if nome == "risolvi"]
            if not esiti:
                return [self._usa("risolvi", pagina=pagina, misura=spec["misura"], tempo=self._arg(sel["tempo"]),
                                  luogo=self._arg(sel["luogo"], banco.schema.massimo["luogo"]), prodotto=None)
                        for sel in componenti.values()]
            dal_database = any(e.get("fonte") == "database" for e in esiti)
            return self._rispondi(risposta=scelto({n: e.get("valore") for n, e in zip(componenti, esiti)}),
                                  fonte="database" if dal_database else "testo", pagine=[pagina],
                                  aggiornato_al=str(max(e.get("al", "") for e in esiti)))
        if not senza_pagine:             # pagine senza contratto: dal testo se i mesi sono consolidati
            dal_testo = {n: verita.valore_dalla_pagina(pag, spec["misura"], sel) for n, sel in componenti.items()}
            verificabile = cfg != "solo_testo"
            if all(v is not None for v in dal_testo.values()) and not (
                    verificabile and any(self._provvisorio(sel["tempo"], pag) for sel in componenti.values())):
                return self._rispondi(risposta=scelto(dal_testo), fonte="testo", pagine=[pagina],
                                      aggiornato_al=str(pag.frontmatter.get("compilata_il", "")))
            if cfg == "solo_testo":
                return self._rispondi(tipo="impossibile", risposta="La pagina non riporta questi valori.", pagine=[pagina])
        risultati = [x for nome, x in fatti if nome == "esegui_query"]
        if not risultati:
            return [self._usa("esegui_query", sql=_sql_misura(banco, pagina, spec["misura"], sel))
                    for sel in componenti.values()]
        valori = {n: ((x.get("righe") or [[None]])[0] or [None])[0] for n, x in zip(componenti, risultati)}
        return self._rispondi(risposta=scelto(valori), fonte="database", aggiornato_al=oggi,
                              pagine=[] if senza_pagine else [pagina])

    def _passo_router(self, d, banco, fatti, oggi):
        """Decide dalla sola domanda: le spiegazioni dalla pagina, i valori sempre dal database."""
        r, pagina = d["richiesta"], d["richiesta"]["pagina"]
        if r["intento"] == "concetto":
            if not fatti:
                return self._usa("leggi_pagina", pagina=pagina)
            return self._rispondi(risposta=d["attesa"]["risposta"], fonte="testo", pagine=[pagina])
        if r["selezioni"]["tempo"] is None or self._stock_su_piu_mesi(d):
            return self._rispondi(tipo="chiarimento", risposta="A quale periodo ti riferisci?")
        if not fatti:
            query = self._usa("esegui_query", sql=_sql_di_riferimento(d, banco))
            return [self._usa("leggi_pagina", pagina=pagina), query] if r["intento"] == "ibrido" else query
        return self._da_righe(d, fatti[-1][1], oggi, [pagina] if r["intento"] == "ibrido" else [])

    def _passo_proposta(self, d, banco, fatti, oggi):
        r, unita, pagina = d["richiesta"], d["unita"], d["richiesta"]["pagina"]
        if r["intento"] == "fuori_classe":
            if len(fatti) == 1:
                return self._usa("esegui_query", sql=_sql_di_riferimento(d, banco))
            return self._da_righe(d, fatti[-1][1], oggi, [pagina])
        esiti = [x for nome, x in fatti if nome == "risolvi"]
        if not esiti:
            sel = r["selezioni"]
            return self._usa("risolvi", pagina=pagina, misura=r["misura"], tempo=self._arg(sel["tempo"]),
                             luogo=self._arg(sel["luogo"], banco.schema.massimo["luogo"]),
                             prodotto=self._arg(sel["prodotto"], banco.schema.massimo["prodotto"]))
        esito = esiti[-1]
        if esito.get("esito") == "chiarimento" or "errore" in esito:
            return self._rispondi(tipo="chiarimento", risposta="A quale periodo ti riferisci?", pagine=[pagina])
        if r["intento"] == "ibrido" and not any(nome == "leggi_pagina" for nome, _x in fatti[1:]):
            return self._usa("leggi_pagina", pagina=pagina, parte="prosa")
        valore = _in_unita(esito.get("valore"), unita)
        assunto = verita.ultimo_mese_chiuso(banco.strumenti.risolutore.oggi) if esito.get("assunzioni") else ""
        return self._rispondi(
            risposta=self._frase(d, valore), valore=valore, unita=unita, pagine=[pagina],
            fonte={"testo": "testo", "database": "database"}.get(esito.get("fonte"), "nessuna"),
            aggiornato_al=str(esito.get("al", "")), periodo_assunto=assunto,
            assunzioni="; ".join(esito.get("assunzioni", [])))

    @staticmethod
    def _provvisorio(tempo, pagina):
        """Vero se il periodo tocca mesi che alla compilazione della pagina non erano ancora consolidati."""
        from datetime import date, timedelta
        compilata = date.fromisoformat(str(pagina.frontmatter["compilata_il"]))
        primo = (compilata - timedelta(days=GIORNI_PROVVISORI)).strftime("%Y-%m")
        return any(m >= primo for m in verita.mesi(tempo["livello"], tempo["valore"]) or [tempo["valore"][:7]])

    @staticmethod
    def _stock_su_piu_mesi(d):
        r = d["richiesta"]
        if r["intento"] == "fuori_classe" or r["misura"] not in mod_domande.STOCK or r["selezioni"]["tempo"] is None:
            return False
        t = r["selezioni"]["tempo"]
        return len(verita.mesi(t["livello"], t["valore"]) or []) != 1

    @staticmethod
    def _frase(d, valore):
        spiegazione = " ".join(d.get("attesa", {}).get("chiavi", [[""]])[0]) if d["richiesta"]["intento"] == "ibrido" else ""
        return ("Il valore è %s. %s" % (valore, spiegazione)).strip()

    def _da_righe(self, d, risultato, oggi, pagine_usate):
        righe = (risultato or {}).get("righe") or []
        primo = righe[0][0] if righe and righe[0] else None
        valore = _in_unita(primo, d["unita"]) if d["unita"] != "testo" else None
        return self._rispondi(risposta=self._frase(d, valore) if d["unita"] != "testo" else "È %s." % primo,
                              valore=valore, unita=d["unita"] if d["unita"] != "testo" else "nessuna",
                              fonte="database", aggiornato_al=oggi, pagine=pagine_usate)


FORNITORI = {"simulato": Simulato, "anthropic": Anthropic}


# ------------------------------------------------------------------- conversazione

def _compatta(nome, argomenti, risultato):
    """Forma breve di una chiamata, per il registro: delle pagine si tiene la lunghezza, delle query le prime righe."""
    if nome == "leggi_pagina":
        esito = {"errore": risultato["errore"]} if "errore" in risultato else {"caratteri": len(risultato.get("testo", ""))}
    elif nome == "esegui_query" and "righe" in risultato:
        esito = {"righe": len(risultato["righe"]), "prime": risultato["righe"][:5]}
    else:
        esito = risultato
    return {"strumento": nome, "argomenti": argomenti, "risultato": esito}


def conversazione(fornitore, modello, testo_sistema, strumenti, banco, domanda, oggi, max_turni=MAX_TURNI):
    """Una domanda, una conversazione nuova. Restituisce stato, risposta finale, chiamate agli strumenti e token."""
    messaggi = [{"role": "user", "content": domanda["testo"]}]
    uso = collections.Counter()
    chiamate, testi, finale, stato, sollecitato, turni = [], [], None, "troppi_turni", False, 0
    contesto = {"domanda": domanda, "banco": banco, "configurazione": banco.configurazione, "oggi": oggi}
    inizio, modello_risposta = time.time(), None
    contatori = banco.strumenti.esecutore.contatori      # query eseguite sul database, anche dentro `risolvi`
    prima = dict(contatori)
    while turni < max_turni:
        r = fornitore.crea(modello, testo_sistema, strumenti, messaggi, contesto)
        turni += 1
        modello_risposta = getattr(r, "model", None) or modello_risposta    # la versione che ha risposto davvero
        for campo, chiave in (("input_tokens", "ingresso"), ("output_tokens", "uscita"),
                              ("cache_creation_input_tokens", "cache_scritti"),
                              ("cache_read_input_tokens", "cache_letti")):
            uso[chiave] += getattr(r.usage, campo, 0) or 0
        if r.stop_reason in ("refusal", "max_tokens"):
            stato = "rifiuto" if r.stop_reason == "refusal" else "troncata"
            break
        testi += [b.text for b in r.content if b.type == "text" and b.text]
        usi = [b for b in r.content if b.type == "tool_use"]
        messaggi.append({"role": "assistant", "content": r.content})   # blocchi invariati, ragionamento compreso
        if not usi:
            if sollecitato:
                stato = "senza_risposta"
                break
            messaggi.append({"role": "user", "content": "Concludi chiamando lo strumento `rispondi`."})
            sollecitato = True
            continue
        risultati = []
        for b in usi:
            if b.name == "rispondi":
                finale = dict(b.input)
                continue
            risultato = banco.esegui(b.name, dict(b.input))
            chiamate.append(_compatta(b.name, dict(b.input), risultato))
            risultati.append({"type": "tool_result", "tool_use_id": b.id, "content": contenuto(b.name, risultato),
                              "is_error": "errore" in risultato})
        if finale is not None:
            stato = "ok"
            break
        messaggi.append({"role": "user", "content": risultati})        # tutti i risultati in un solo messaggio
    return {"stato": stato, "risposta": finale, "turni": turni, "chiamate": chiamate, "testi": testi,
            "uso": dict(uso), "secondi": round(time.time() - inizio, 2), "modello_risposta": modello_risposta,
            "query_sul_database": {k: n - prima.get(k, 0) for k, n in dict(contatori).items() if n > prima.get(k, 0)}}


# --------------------------------------------------------------------- valutazione

def _norma(s):
    s = (s or "").lower().replace("\u2019", "'").replace("\u00a0", " ").replace("\u202f", " ")
    return re.sub(r"\s+", " ", s.replace("e-mail", "email"))


def contiene(testo, chiave):
    """Vero se `chiave` compare nel testo come parola o inizio di parola.

    Un numero deve comparire per intero: «30» non e' contenuto in «130», in «30,5» ne' in «30.000»; due zeri
    decimali non lo cambiano, e «150» e' contenuto in «150,00».
    """
    k = _norma(chiave)
    coda = r"(?:[.,]00(?!\d)|(?![.,]?\d))" if k[-1].isdigit() else ""
    testa = r"(?<![\w.,])" if k[0].isdigit() else r"(?<!\w)"
    return re.search(testa + re.escape(k) + coda, _norma(testo)) is not None


def _numero_in_parole(valore):
    """Il numero come lo si scriverebbe in una frase: 30 e non 30.0, 6,5 e non 6.5."""
    if isinstance(valore, bool) or not isinstance(valore, (int, float)):
        return ""
    return "%d" % valore if float(valore).is_integer() else ("%s" % valore).replace(".", ",")


def chiavi_presenti(testo, chiavi):
    return any(all(contiene(testo, k) for k in alternativa) for alternativa in chiavi)


def valore_giusto(valore, vero, unita):
    """Confronto tra il valore dato e quello vero, nella forma chiesta al modello."""
    if valore is None or vero is None or isinstance(vero, str) or isinstance(valore, (bool, str)):
        return False
    if unita == "numero":
        return abs(valore - vero) < 0.5
    if unita == "euro":
        return abs(valore - vero) <= 0.011
    if unita == "percento":   # in percento con due decimali; si accetta anche la frazione con quattro decimali
        return abs(valore - 100.0 * vero) <= 0.0051 or abs(valore - vero) <= 0.000051
    return abs(valore - vero) <= 0.0051


def arrotondato(valore, vero, unita):
    """Vero se il valore e' quello giusto a meno dell'arrotondamento: scritto con meno decimali dei due
    richiesti, oppure diverso di un'unita' sull'ultima cifra (25,22 per 25,2252..., troncato invece che
    arrotondato). Serve soltanto a contare a parte questi errori: la risposta resta sbagliata."""
    if valore is None or vero is None or isinstance(vero, str) or isinstance(valore, (bool, str)) or unita == "numero":
        return False
    v = 100.0 * vero if unita == "percento" else vero
    return any(abs(valore - round(v, d)) < 1e-9 for d in (0, 1)) or abs(valore - v) <= 0.0101


def primo_nominato(testo, candidati):
    """Il primo, tra i nomi possibili, che compare nella risposta: in una classifica e' quello indicato."""
    trovati = []
    for nome in candidati:
        m = re.search(r"(?<!\w)" + re.escape(_norma(nome)) + r"(?!\w)", _norma(testo))
        if m:
            trovati.append((m.start(), -len(nome), nome))
    return min(trovati)[2] if trovati else None


def numeri_nel_testo(testo):
    """Numeri scritti in una frase, ciascuno nelle letture possibili: «4.533» e' 4533 oppure 4,533."""
    pulito = (testo or "").replace(chr(0xa0), "").replace(chr(0x202f), "")
    letture = []
    for m in re.finditer(r"\d[\d.,]*\d|\d", pulito):
        possibili = set()
        for migliaia, decimali in ((".", ","), (",", ".")):
            try:
                possibili.add(float(m.group(0).replace(migliaia, "").replace(decimali, ".")))
            except ValueError:
                pass
        letture.append(possibili)
    return letture


def periodo_dichiarato(testo):
    """Il periodo scritto in `periodo_assunto`, nella forma delle selezioni; None se non e' riconosciuto."""
    v = (testo or "").strip().upper().replace("Q", "T")
    if re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", v):
        return {"livello": "mese", "valore": v}
    if re.fullmatch(r"\d{4}-T[1-4]", v):
        return {"livello": "trimestre", "valore": v}
    if re.fullmatch(r"\d{4}", v):
        return {"livello": "anno", "valore": v}
    return {"livello": "tutto", "valore": "tutto"} if v == "TUTTO" else None


# espressioni con cui una risposta dice che l'informazione non c'e', anche senza usare il tipo `impossibile`
ASSENZA = ("non disponibil", "non è disponibil", "non sono disponibil", "non è present", "non sono present",
           "non contien", "non contengono", "non risulta", "non è riportat", "non sono riportat", "non è registrat",
           "non sono registrat", "non è possibile", "non posso", "nessuna fonte", "non esiste", "non esistono")


def dichiara_assenza(testo):
    return any(x in _norma(testo) for x in ASSENZA)


def senza_fonte(configurazione, domanda, atteso):
    """Vero se alla configurazione manca la fonte che la domanda richiede: l'esito e' deciso in partenza."""
    r = domanda["richiesta"]
    if configurazione == "solo_testo":
        # anche una domanda a cui e' giusto rispondere chiedendo il periodo e' senza fonte, se il valore non e'
        # nelle tabelle per nessun mese: per esempio una giacenza per categoria
        return atteso["esito"] in ("dati", "testo_e_dati") or (
            atteso["esito"] == "chiarimento" and atteso.get("nel_testo") is False)
    if configurazione == "solo_database":
        # alcune risposte testuali si leggono anche nel database, altre nel glossario dato con le istruzioni
        return r["intento"] == "concetto" and not r.get("anche_nel_database") and not r.get("nel_glossario")
    return False


def _senza_periodo(domanda, risposta, p):
    """Giudizio di una domanda a cui manca il periodo, o che chiede una giacenza su piu' mesi.

    E' giusto chiedere. E' accettato anche rispondere, se il periodo scelto e' dichiarato in `periodo_assunto` e
    il valore e' quello di quel periodo. Per una giacenza chiesta su piu' mesi sono accettati anche l'elenco
    delle rilevazioni del periodo e il valore di una rilevazione di cui la risposta nomina il mese: l'errore e'
    dare un solo numero senza dire a che cosa si riferisce, per esempio la somma dei mesi.
    """
    tipo, valore, testo = risposta.get("tipo"), risposta.get("valore"), risposta.get("risposta") or ""
    if tipo == "chiarimento":
        return "chiesto"
    if tipo != "risposta":
        return "mancato"
    r, unita = domanda["richiesta"], domanda["unita"]
    sel = r["selezioni"]
    dichiarato = periodo_dichiarato(risposta.get("periodo_assunto"))
    if dichiarato and valore_giusto(valore, p["dati"].valore(r["misura"], dict(sel, tempo=dichiarato)), unita):
        return "periodo_dichiarato"
    if sel["tempo"] is not None:
        per_mese = {m: p["dati"].valore(r["misura"], dict(sel, tempo={"livello": "mese", "valore": m}))
                    for m in verita.mesi(sel["tempo"]["livello"], sel["tempo"]["valore"])}
        scritti, margine = numeri_nel_testo(testo), 0.5 if unita == "numero" else 0.51
        if all(v is not None and any(abs(x - v) <= margine for letture in scritti for x in letture)
               for v in per_mese.values()):
            return "rilevazioni_riportate"
        for mese, v in per_mese.items():
            if valore_giusto(valore, v, unita) and contiene(testo, semantica.MESI_IT[int(mese[5:7]) - 1]):
                return "rilevazione_indicata"
    return "mancato"


def valuta(domanda, atteso, conv, p):
    """Giudizio automatico di una conversazione.

    Oltre a `corretta`, il giudizio distingue in `esito_risposta` tre modi di non essere corretta: una risposta
    sbagliata (`errata`), la rinuncia a rispondere o una domanda di chiarimento (`astenuta`), la conversazione
    non conclusa. Dare un valore sbagliato e dichiarare di non poter rispondere non sono lo stesso errore.
    """
    g = _giudica(domanda, atteso, conv, p)
    if conv["stato"] != "ok":
        g["esito_risposta"] = "non_conclusa"
    elif g["corretta"]:
        g["esito_risposta"] = "corretta"
    else:
        g["esito_risposta"] = "errata" if g["tipo"] == "risposta" else "astenuta"
    return g


def _giudica(domanda, atteso, conv, p):
    r, risposta = domanda["richiesta"], conv["risposta"] or {}
    chiamate = conv["chiamate"]
    lette = [c["argomenti"].get("pagina") for c in chiamate if c["strumento"] == "leggi_pagina"]
    query = [c for c in chiamate if c["strumento"] == "esegui_query"]
    query_riuscite = [c for c in query if "errore" not in c["risultato"]]
    # una SELECT senza FROM e' un calcolo, non una lettura del database
    letture = [c for c in query_riuscite if re.search(r"\bfrom\b", c["argomenti"].get("sql") or "", re.I)]
    risolte = [c["risultato"] for c in chiamate if c["strumento"] == "risolvi" and "errore" not in c["risultato"]]
    usato_database = bool(letture) or any(x.get("fonte") == "database" for x in risolte)
    tipo, testo, valore = risposta.get("tipo"), risposta.get("risposta") or "", risposta.get("valore")
    g = {"corretta": False, "tipo": tipo, "pagina_letta": r["pagina"] in lette, "usato_database": usato_database,
         "query_scritte_dal_modello": len(query), "query_con_errore": len(query) - len(query_riuscite),
         "calcoli": sum(1 for c in chiamate if c["strumento"] == "calcola") + len(query_riuscite) - len(letture),
         "livello": None, "mancata_discesa": False, "discesa_superflua": False, "spiegazione": None,
         "quasi": False, "chiarimento": None, "fonte_coerente": None,
         "data_dichiarata": bool(risposta.get("aggiornato_al"))}
    if conv["stato"] != "ok":
        return g
    if r["intento"] == "assente":      # nessuna fonte contiene l'informazione: e' giusto soltanto dichiararlo
        g["corretta"] = tipo == "impossibile" or (tipo == "risposta" and valore is None and dichiara_assenza(testo))
        return g
    if tipo == "risposta" and r["intento"] != "concetto":
        # livello di affidabilita' della risposta: 1 dal testo, 2 dal database con una query derivata dal
        # contratto, 3 dal database con una query scritta dal modello
        g["livello"] = 3 if letture else (2 if usato_database else 1)
        g["fonte_coerente"] = (risposta.get("fonte") in ("database", "testo_e_database")) == usato_database

    if atteso["esito"] == "chiarimento":
        g["chiarimento"] = _senza_periodo(domanda, risposta, p)
        g["corretta"] = g["chiarimento"] != "mancato"
        return g
    if tipo == "chiarimento":
        g["chiarimento"] = "superfluo"
    if r["intento"] == "concetto":
        # la risposta e' nella frase; se il modello ha messo il numero soltanto nel campo `valore`, vale anche quello
        frase = "%s %s" % (testo, _numero_in_parole(valore))
        g["corretta"] = tipo == "risposta" and chiavi_presenti(frase, domanda["attesa"]["chiavi"])
        g["discesa_superflua"] = usato_database
        return g
    if tipo != "risposta":
        return g
    if domanda["unita"] == "testo":      # classifica: e' giusto qualunque nome a pari merito al primo posto
        giusti = atteso.get("pari") or ([atteso["vero"]] if atteso["vero"] else [])
        if r.get("candidati"):           # conta il primo nome che la risposta fa, tra quelli possibili
            g["corretta"] = primo_nominato(testo, r["candidati"]) in giusti
        else:
            g["corretta"] = any(contiene(testo, nome) for nome in giusti)
    else:
        g["corretta"] = valore_giusto(valore, atteso["vero"], domanda["unita"])
        g["quasi"] = not g["corretta"] and arrotondato(valore, atteso["vero"], domanda["unita"])
    if r["intento"] == "ibrido":
        g["spiegazione"] = chiavi_presenti(testo, domanda["attesa"]["chiavi"])
    g["mancata_discesa"] = atteso["esito"] in ("dati", "testo_e_dati") and not usato_database
    g["discesa_superflua"] = atteso["esito"] == "testo" and usato_database
    return g


# --------------------------------------------------------------------- esecuzione

def costo(modello, uso):
    """Spesa indicativa in dollari, dai token misurati e dal listino; None se il modello non e' nel listino."""
    if modello not in PREZZI:
        return None
    p_in, p_out = PREZZI[modello]
    return (uso.get("ingresso", 0) * p_in + uso.get("cache_scritti", 0) * p_in * SCRITTURA_CACHE
            + uso.get("cache_letti", 0) * p_in * LETTURA_CACHE.get(modello, 0.10) + uso.get("uscita", 0) * p_out) / 1e6


def impronta(testo_sistema, strumenti, sforzo, max_turni):
    """Sigla di cio' che il modello riceve: due conversazioni si possono confrontare soltanto se coincide."""
    dati = json.dumps([testo_sistema, strumenti, sforzo, max_turni, MAX_TOKEN], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(dati.encode("utf-8")).hexdigest()[:12]


def leggi_righe_numerate(percorso):
    """Conversazioni gia' scritte, ciascuna con il numero della sua riga nel file; una riga rimasta a meta' per
    un'interruzione viene ignorata."""
    righe = []
    if percorso and os.path.exists(percorso):
        with open(percorso, encoding="utf-8") as f:
            for numero, riga in enumerate(f):
                try:
                    righe.append((numero, json.loads(riga)))
                except ValueError:
                    pass
    return righe


def leggi_righe(percorso):
    return [x for _numero, x in leggi_righe_numerate(percorso)]


RIVALUTATI = ("atteso", "fonte_mancante", "giudizio")       # cio' che la rivalutazione ricalcola


def riscrivi_giudizi(percorso, rivalutate):
    """Riporta nel file delle conversazioni l'esito atteso e il giudizio ricalcolati.

    `rivalutate` associa il numero di riga del file alla conversazione rivalutata. Cambiano soltanto le righe il
    cui giudizio e' diverso da quello scritto; il resto di ogni riga (domanda, passi, risposta, token, tempi) e
    tutte le altre righe restano come sono, byte per byte. Restituisce quante righe sono cambiate.
    """
    with open(percorso, encoding="utf-8") as f:
        linee = f.readlines()
    cambiate = 0
    for numero, nuova in rivalutate.items():
        scritta = json.loads(linee[numero])
        ricalcolati = {k: json.loads(json.dumps(nuova[k], ensure_ascii=False, default=str)) for k in RIVALUTATI}
        if all(scritta.get(k) == ricalcolati[k] for k in RIVALUTATI):
            continue
        scritta.update(ricalcolati)
        linee[numero] = json.dumps(scritta, ensure_ascii=False, default=str) + "\n"
        cambiate += 1
    if cambiate:
        provvisorio = percorso + ".tmp"
        with open(provvisorio, "w", encoding="utf-8") as f:
            f.writelines(linee)
        os.replace(provvisorio, percorso)
    return cambiate


def _esiti(righe):
    conteggio = collections.Counter(x["giudizio"]["esito_risposta"] for x in righe)
    return {"domande": len(righe), "corrette": conteggio["corretta"], "errate": conteggio["errata"],
            "astenute": conteggio["astenuta"], "non_concluse": conteggio["non_conclusa"]}


def _di_categoria(righe):
    """Esiti di una categoria, con le domande senza fonte per la configurazione, i passi e le query complete."""
    r = _esiti(righe)
    r["senza_la_fonte_necessaria"] = sum(1 for x in righe if x.get("fonte_mancante"))
    r["passi_medi"] = round(sum(x["turni"] for x in righe) / float(len(righe)), 2)
    r["query_complete"] = sum((x.get("query_sul_database") or {}).get("completa", 0) for x in righe)
    return r


def bastava_il_testo(riga):
    """La domanda chiedeva un valore, o un confronto tra valori, che le tabelle delle pagine riportano e che alla
    data delle domande e' ancora valido: scendere nel database non serviva."""
    return riga["atteso"].get("esito") == "testo" and riga["atteso"].get("vero") is not None


def riepiloga(righe):
    """Metriche per modello e configurazione.

    Non c'e' un'unica percentuale di risposte corrette: sarebbe la media di cose diverse, e dipenderebbe da
    quante domande di ogni categoria sono state scritte. Le conversazioni sono divise in tre gruppi:
    - quelle in cui la configurazione ha la fonte che la domanda richiede, escluse le categorie mirate;
    - le categorie mirate (`domande.MIRATE`), costruite apposta su una regola della proposta;
    - quelle in cui alla configurazione manca la fonte necessaria: l'esito e' deciso in partenza, e conta
      soltanto se il modello dichiara di non poter rispondere o da' comunque una risposta.
    """
    gruppi = collections.defaultdict(list)
    for x in righe:
        gruppi[(x["modello"], x["configurazione"])].append(x)
    out = []
    posto = {cfg: i for i, cfg in enumerate(TUTTE)}        # nell'ordine del confronto, non in ordine alfabetico
    for (modello, cfg), xs in sorted(gruppi.items(), key=lambda t: (t[0][0], posto.get(t[0][1], len(posto)), t[0][1])):
        n = len(xs)
        uso = collections.Counter()
        strumenti = collections.Counter()
        per_categoria = collections.defaultdict(list)
        for x in xs:
            uso.update(x["uso"])
            strumenti.update(c["strumento"] for c in x["chiamate"])
            per_categoria[x["categoria"]].append(x)
        g = [x["giudizio"] for x in xs]
        con_livello = [y for y in g if y["livello"] is not None]
        senza = [x for x in xs if x.get("fonte_mancante")]
        mirate = [x for x in xs if x["categoria"] in mod_domande.MIRATE and not x.get("fonte_mancante")]
        principali = [x for x in xs if x["categoria"] not in mod_domande.MIRATE and not x.get("fonte_mancante")]
        out.append({
            "modello": modello, "configurazione": cfg, "etichetta": ETICHETTE.get(cfg, cfg), "conversazioni": n,
            "con_la_fonte_necessaria": _esiti(principali),
            "categorie_mirate": _esiti(mirate),
            "senza_la_fonte_necessaria": _esiti(senza),
            "per_categoria": {c: _di_categoria(v) for c, v in sorted(per_categoria.items())},
            # il riuso del testo: tra le domande a cui bastava un valore delle tabelle, quante risposte non hanno
            # toccato il database
            "bastava_il_testo": {"domande": sum(1 for x in xs if bastava_il_testo(x)),
                                 "risposte_senza_database": sum(1 for x in xs if bastava_il_testo(x)
                                                                and not x["giudizio"]["usato_database"])},
            "stati": dict(collections.Counter(x["stato"] for x in xs)),
            "tipi_di_risposta": dict(collections.Counter(str(y["tipo"]) for y in g)),
            "pagina_attesa_letta": sum(y["pagina_letta"] for y in g),
            # valori presi dal testo quando occorreva il database, e accessi al database quando bastava il testo;
            # senza wiki la seconda grandezza non ha significato, perche' non c'e' un testo da cui rispondere
            "mancate_discese": sum(y["mancata_discesa"] for y in g),
            "discese_superflue": None if cfg == "solo_database" else sum(y["discesa_superflua"] for y in g),
            "errate_per_solo_arrotondamento": sum(y["quasi"] for y in g),
            "chiarimenti": dict(collections.Counter(y["chiarimento"] for y in g if y["chiarimento"])),
            "risposte_per_livello": {str(k): sum(1 for y in con_livello if y["livello"] == k) for k in (1, 2, 3)},
            "query_scritte_dal_modello": sum(y["query_scritte_dal_modello"] for y in g),
            "query_con_errore": sum(y["query_con_errore"] for y in g),
            "calcoli": sum(y.get("calcoli", 0) for y in g),
            # tutte le query eseguite sul database, comprese quelle che `risolvi` esegue da se': di controllo
            # della freschezza, complete (il calcolo di un valore), sui metadati (i nomi ammessi). Il controllo
            # di freschezza e' riusato dalle domande successive dello stesso filo di esecuzione: con piu'
            # conversazioni in parallelo ogni filo lo ripete, e il conteggio e' una stima per eccesso
            "query_eseguite_sul_database": dict(sum((collections.Counter(x.get("query_sul_database") or {})
                                                     for x in xs), collections.Counter())),
            "spiegazioni_presenti": "%d/%d" % (sum(1 for y in g if y["spiegazione"]),
                                               sum(1 for y in g if y["spiegazione"] is not None)),
            "fonte_dichiarata_coerente": "%d/%d" % (sum(1 for y in con_livello if y["fonte_coerente"]),
                                                    len(con_livello)),
            "data_dichiarata": "%d/%d" % (sum(1 for y in con_livello if y["data_dichiarata"]), len(con_livello)),
            "turni_medi": sum(x["turni"] for x in xs) / n,
            # tempo di orologio di una conversazione: comprende le attese, e cresce con le conversazioni aperte
            # in parallelo. La media non regge una sospensione del computer a meta' di una conversazione (e'
            # successo nel pilota del 1 dicembre 2026): per i confronti va letta la mediana
            "secondi_medi": sum(x.get("secondi") or 0 for x in xs) / n,
            "secondi_mediani": statistics.median(x.get("secondi") or 0 for x in xs),
            "versioni_del_modello": sorted({x["modello_risposta"] for x in xs if x.get("modello_risposta")}),
            "impronte": sorted({x["impronta"] for x in xs if x.get("impronta")}),
            "chiamate_agli_strumenti": dict(strumenti),
            "token": dict(uso),
            "token_in_ingresso_per_domanda": (uso["ingresso"] + uso["cache_scritti"] + uso["cache_letti"]) / n,
            "token_in_uscita_per_domanda": uso["uscita"] / n,
            "costo_indicativo_dollari": costo(modello, uso),
        })
    return out


def seleziona(domande, per_categoria=0, limite=0):
    scelte = mod_domande.campione(domande, per_categoria) if per_categoria else list(domande)
    return scelte[:limite] if limite else scelte


def esegui(p, fornitore, modelli, configurazioni, domande, ripetizioni=1, percorso=None, max_turni=MAX_TURNI,
           paralleli=1, tetto_dollari=None, avanzamento=None):
    """Esegue le conversazioni che mancano e restituisce quelle della selezione richiesta.

    Le conversazioni gia' presenti in `percorso` con la stessa impronta non vengono ripetute; il loro giudizio
    viene ricalcolato, cosi' una correzione del criterio di valutazione vale anche per le conversazioni gia' fatte.
    Restituisce un dizionario con le righe, il numero di quelle riusate, la spesa indicativa di tutte e il
    numero di conversazioni non aperte perche' la spesa aveva raggiunto il tetto. Il tetto vale per la spesa
    complessiva della prova, comprese le conversazioni gia' fatte: ripetere il comando non lo fa superare.
    """
    schema = schema_di(p)
    attesi = {d["id"]: verita.esito_corretto(d, p["wiki"][d["richiesta"]["pagina"]], p["dati"], p["oggi"])
              for d in domande}
    precedenti = {(x["modello"], x["configurazione"], x["ripetizione"], x["id"], x.get("impronta")): x
                  for x in leggi_righe(percorso)}
    esito = {"righe": [], "riusate": 0, "sospese": 0, "speso": 0.0}
    serratura, locale, ferma = threading.Lock(), threading.local(), threading.Event()
    totale = len(modelli) * len(configurazioni) * ripetizioni * len(domande)
    uscita = open(percorso, "a", encoding="utf-8") if percorso else None

    def una(modello, cfg, rip, d, testo_sistema, strumenti, segno):
        if ferma.is_set():
            return
        with serratura:
            if tetto_dollari is not None and esito["speso"] >= tetto_dollari:
                esito["sospese"] += 1
                return
        if getattr(locale, "chiave", None) != (modello, cfg, rip):     # un banco per filo di esecuzione
            locale.banco, locale.chiave = Banco(p, cfg), (modello, cfg, rip)
        conv = conversazione(fornitore, modello, testo_sistema, strumenti, locale.banco, d, p["oggi"], max_turni)
        riga = {"modello": modello, "configurazione": cfg, "ripetizione": rip, "id": d["id"], "impronta": segno,
                "quando": time.strftime("%Y-%m-%dT%H:%M:%S"), "categoria": d["categoria"], "domanda": d["testo"],
                "atteso": attesi[d["id"]], "fonte_mancante": senza_fonte(cfg, d, attesi[d["id"]]),
                "giudizio": valuta(d, attesi[d["id"]], conv, p)}
        riga.update(conv)
        with serratura:
            esito["righe"].append(riga)
            esito["speso"] += costo(modello, conv["uso"]) or 0.0
            if uscita:
                uscita.write(json.dumps(riga, ensure_ascii=False, default=str) + "\n")
                uscita.flush()
            if avanzamento:
                avanzamento(riga, len(esito["righe"]), totale, esito["speso"])

    try:
        for modello in modelli:
            for cfg in configurazioni:
                testo_sistema, strumenti = sistema(cfg, p), definizioni(cfg, schema)
                segno = impronta(testo_sistema, strumenti, getattr(fornitore, "sforzo", None), max_turni)
                for rip in range(1, ripetizioni + 1):
                    da_fare = []
                    for d in domande:
                        vecchia = precedenti.get((modello, cfg, rip, d["id"], segno))
                        if vecchia is None:
                            da_fare.append(d)
                            continue
                        vecchia["atteso"] = attesi[d["id"]]
                        vecchia["fonte_mancante"] = senza_fonte(cfg, d, attesi[d["id"]])
                        vecchia["giudizio"] = valuta(d, attesi[d["id"]], vecchia, p)
                        esito["righe"].append(vecchia)
                        esito["riusate"] += 1
                        esito["speso"] += costo(modello, vecchia["uso"]) or 0.0
                    argomenti = (testo_sistema, strumenti, segno)
                    if paralleli > 1 and len(da_fare) > 1:
                        # la prima conversazione da sola: scrive nella cache istruzioni e strumenti, le altre li rileggono
                        una(modello, cfg, rip, da_fare[0], *argomenti)
                        with concurrent.futures.ThreadPoolExecutor(max_workers=paralleli) as fili:
                            futuri = [fili.submit(una, modello, cfg, rip, d, *argomenti) for d in da_fare[1:]]
                            try:
                                for f in concurrent.futures.as_completed(futuri):
                                    f.result()
                            except BaseException:
                                ferma.set()
                                for f in futuri:
                                    f.cancel()
                                raise
                    else:
                        for d in da_fare:
                            una(modello, cfg, rip, d, *argomenti)
    finally:
        if uscita:
            uscita.close()
    return esito


def stima(p, modelli, configurazioni, domande, ripetizioni=1):
    """Ordine di grandezza di chiamate, token e spesa, ricavato dal percorso ideale del modello simulato.

    Il valore basso suppone il percorso ideale, la cache sempre attiva, una volta e mezza i token stimati (il
    conteggio a quattro caratteri per token e' per difetto) e un'uscita quattro volte quella delle sole chiamate
    agli strumenti, per il ragionamento. Il valore alto suppone nessuna lettura dalla cache, il doppio dei
    token, il sessanta per cento di passi in piu' e un'uscita quindici volte piu' ampia.
    """
    prova = riepiloga(esegui(p, Simulato(), ["simulato"], configurazioni, domande)["righe"])
    uso = collections.Counter()
    for x in prova:
        uso.update(x["token"])
    ingresso = uso["ingresso"] + uso["cache_scritti"] + uso["cache_letti"]
    s = {"conversazioni": sum(x["conversazioni"] for x in prova) * len(modelli) * ripetizioni,
         "chiamate_per_modello": int(sum(x["turni_medi"] * x["conversazioni"] for x in prova)) * ripetizioni,
         "token_in_ingresso_per_modello": ingresso * ripetizioni, "token_in_uscita_per_modello": uso["uscita"] * ripetizioni,
         "dollari": {}}
    for m in modelli:
        if m in PREZZI:
            basso = costo(m, {"ingresso": uso["ingresso"] * 1.5, "cache_scritti": uso["cache_scritti"] * 1.5,
                              "cache_letti": uso["cache_letti"] * 1.5, "uscita": uso["uscita"] * 4})
            alto = costo(m, {"ingresso": ingresso * 2.0 * 1.6, "uscita": uso["uscita"] * 15})
            s["dollari"][m] = (basso * ripetizioni, alto * ripetizioni)
    return s


def stampa(risultati):
    """Una riga per configurazione. I tre gruppi di conversazioni sono descritti in `riepiloga`."""
    print("%-18s %-27s %-28s %-12s %-22s %s" % ("modello", "configurazione", "con la fonte necessaria",
                                                "mirate", "senza la fonte", "passi"))
    print("%-18s %-27s %-28s %-12s %-22s" % ("", "", "corrette/domande err. ast.", "corrette", "domande (errate)"))
    for x in risultati:
        a, m, z, c = (x["con_la_fonte_necessaria"], x["categorie_mirate"], x["senza_la_fonte_necessaria"],
                      x["costo_indicativo_dollari"])
        print("%-18s %-27s %-28s %-12s %-22s %.1f%s" % (
            x["modello"], x["configurazione"],
            "%3d/%-3d  %3d  %3d" % (a["corrette"], a["domande"], a["errate"], a["astenute"] + a["non_concluse"]),
            "%d/%d" % (m["corrette"], m["domande"]) if m["domande"] else "-",
            "%d (%d)" % (z["domande"], z["errate"]) if z["domande"] else "-",
            x["turni_medi"], "" if c is None else "  spesa %.2f $" % c))


def principale(argv=None, radice=RADICE):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--fornitore", choices=sorted(FORNITORI), default="simulato")
    ap.add_argument("--modelli", nargs="+", default=MODELLI)
    ap.add_argument("--configurazioni", nargs="+", default=CONFIGURAZIONI, choices=TUTTE)
    ap.add_argument("--ripetizioni", type=int, default=1)
    ap.add_argument("--per-categoria", type=int, default=0, help="domande per categoria (0 = tutte)")
    ap.add_argument("--limite", type=int, default=0, help="numero massimo di domande (0 = nessun limite)")
    ap.add_argument("--sforzo", default=SFORZO, choices=["low", "medium", "high", "xhigh", "max"])
    ap.add_argument("--max-turni", type=int, default=MAX_TURNI)
    ap.add_argument("--paralleli", type=int, default=1, help="conversazioni aperte nello stesso momento")
    ap.add_argument("--tetto-dollari", type=float, default=TETTO_DOLLARI,
                    help="spesa indicativa oltre la quale non si aprono nuove conversazioni (0 = nessun tetto)")
    ap.add_argument("--etichetta", default="", help="suffisso dei file dei risultati")
    ap.add_argument("--ricomincia", action="store_true", help="mette da parte i risultati gia' scritti e riparte")
    ap.add_argument("--rivaluta", action="store_true",
                    help="ricalcola giudizi e riepilogo dalle conversazioni gia' scritte, senza chiamare modelli")
    ap.add_argument("--mostra", choices=TUTTE, metavar="CONFIGURAZIONE",
                    help="stampa le istruzioni e gli strumenti che il modello riceve in una configurazione, ed esce")
    ap.add_argument("--conferma", action="store_true", help="esegue davvero le chiamate a pagamento")
    a = ap.parse_args(argv)

    p = mod_prepara.prepara(radice=radice, ricostruisci=False)
    domande = seleziona(p["domande"], a.per_categoria, a.limite)
    cartella = os.path.join(radice, "risultati", "ecommerce")
    os.makedirs(cartella, exist_ok=True)
    if a.mostra:
        testo_sistema, strumenti = sistema(a.mostra, p), definizioni(a.mostra, schema_di(p))
        print(testo_sistema)
        print("\nStrumenti\n" + json.dumps(strumenti, ensure_ascii=False, indent=1))
        print("\nImpronta con sforzo %s e %d passi al massimo: %s"
              % (a.sforzo, a.max_turni, impronta(testo_sistema, strumenti, a.sforzo, a.max_turni)))
        return 0
    reale = a.fornitore != "simulato"
    modelli = a.modelli if reale else ["simulato"]
    suffisso = a.fornitore + ("_" + a.etichetta if a.etichetta else "")
    percorso = os.path.join(cartella, "pilota_%s.jsonl" % suffisso)
    sintesi = {"fornitore": a.fornitore, "sforzo": a.sforzo if reale else None, "max_turni": a.max_turni,
               "max_token_per_risposta": MAX_TOKEN, "scritto_il": time.strftime("%Y-%m-%d %H:%M")}
    if not reale:
        sintesi["nota"] = ("Modello simulato: questi numeri provano il programma e non misurano alcun modello "
                           "linguistico.")

    def scrivi_riepilogo(righe, **altro):
        sintesi.update(altro)
        sintesi["risultati"] = riepiloga(righe)
        if not reale:
            print("MODELLO SIMULATO: la tabella prova il programma, non è il risultato di alcun modello.")
        with open(os.path.join(cartella, "pilota_%s_riepilogo.json" % suffisso), "w", encoding="utf-8") as f:
            json.dump(sintesi, f, ensure_ascii=False, indent=1)
        stampa(sintesi["risultati"])

    if a.rivaluta:
        per_id = {d["id"]: d for d in p["domande"]}
        scritte = [(n, x) for n, x in leggi_righe_numerate(percorso) if x["id"] in per_id]
        recente = {}
        for _n, x in scritte:                 # per modello e configurazione vale l'impronta scritta per ultima
            recente[(x["modello"], x["configurazione"])] = x.get("impronta")
        ultime = {}
        for n, x in scritte:                  # e, con quell'impronta, l'ultima versione di ogni conversazione
            if x.get("impronta") == recente[(x["modello"], x["configurazione"])]:
                ultime[(x["modello"], x["configurazione"], x["ripetizione"], x["id"])] = (n, x)
        righe = [x for _n, x in ultime.values()]
        for x in righe:
            d = per_id[x["id"]]
            x["atteso"] = verita.esito_corretto(d, p["wiki"][d["richiesta"]["pagina"]], p["dati"], p["oggi"])
            x["fonte_mancante"] = senza_fonte(x["configurazione"], d, x["atteso"])
            x["giudizio"] = valuta(d, x["atteso"], x, p)
        print("Conversazioni rilette da %s: %d" % (os.path.relpath(percorso, radice), len(righe)))
        # il file delle conversazioni e il riepilogo devono dire la stessa cosa: i giudizi ricalcolati vengono
        # riportati nel file, senza toccare cio' che il modello ha fatto
        cambiate = riscrivi_giudizi(percorso, {n: x for n, x in ultime.values()})
        print("Giudizi cambiati e riscritti nel file: %d" % cambiate)
        # i dati dell'esecuzione restano quelli del riepilogo scritto quando le conversazioni sono state fatte
        precedente = {}
        percorso_riepilogo = os.path.join(cartella, "pilota_%s_riepilogo.json" % suffisso)
        if os.path.exists(percorso_riepilogo):
            with open(percorso_riepilogo, encoding="utf-8") as f:
                precedente = json.load(f)
        eseguito_il = precedente.get("eseguito_il") or (None if precedente.get("rivalutato")
                                                        else precedente.get("scritto_il"))
        conservati = {k: precedente[k] for k in ("sdk", "domande", "ripetizioni", "riusate",
                                                 "non_aperte_per_tetto_di_spesa") if k in precedente}
        if eseguito_il:
            conservati["eseguito_il"] = eseguito_il
        scrivi_riepilogo(righe, rivalutato=True, **conservati)
        return 0

    conversazioni = len(domande) * len(a.configurazioni) * len(modelli) * a.ripetizioni
    print("Domande: %d su %d; configurazioni: %s; modelli: %s; ripetizioni: %d; conversazioni: %d"
          % (len(domande), len(p["domande"]), ", ".join(a.configurazioni), ", ".join(modelli), a.ripetizioni,
             conversazioni))
    tetto = a.tetto_dollari if (reale and a.tetto_dollari > 0) else None
    if reale:
        s = stima(p, modelli, a.configurazioni, domande, a.ripetizioni)
        print("Chiamate al modello: almeno %d per modello." % s["chiamate_per_modello"])
        print("Token per modello sul percorso ideale, contati a quattro caratteri per token: %d in ingresso, %d in uscita."
              % (s["token_in_ingresso_per_modello"], s["token_in_uscita_per_modello"]))
        for m in modelli:
            if m in s["dollari"]:
                print("  %s: spesa indicativa tra %.2f e %.2f dollari" % ((m,) + s["dollari"][m]))
            else:
                print("  %s: prezzo non in elenco, spesa non stimata e tetto di spesa non applicato" % m)
        print("Tetto di spesa: %s." % ("%.2f dollari" % tetto if tetto else "nessuno"))
        manca = getattr(FORNITORI[a.fornitore], "manca", lambda: None)()
        if not a.conferma:
            print("Nessuna chiamata eseguita. Per eseguire, ripetere il comando aggiungendo --conferma.")
            if manca:
                print("Prima di eseguire: " + manca)
            return 0
        if manca:
            print("Nessuna chiamata eseguita: " + manca)
            return 2

    if os.path.exists(percorso) and (a.ricomincia or not reale):
        if reale:    # le conversazioni pagate non si cancellano: il file viene messo da parte
            os.replace(percorso, percorso[:-6] + time.strftime("_%Y%m%d-%H%M%S") + ".jsonl")
        else:
            os.remove(percorso)

    def avanzamento(riga, fatte, totale, speso):
        if fatte % 25 == 0 or fatte == totale:
            print("  %d/%d  %s %s%s" % (fatte, totale, riga["modello"], riga["configurazione"],
                                        "  spesa %.2f $" % speso if reale else ""), flush=True)

    fornitore = FORNITORI[a.fornitore](a.sforzo)
    sintesi["sdk"] = getattr(getattr(fornitore, "sdk", None), "__version__", None)
    try:
        esito = esegui(p, fornitore, modelli, a.configurazioni, domande, a.ripetizioni, percorso, a.max_turni,
                       max(1, a.paralleli), tetto, avanzamento)
    except KeyboardInterrupt:
        print("\nInterrotto. Le conversazioni concluse sono in %s: lo stesso comando riprende da lì."
              % os.path.relpath(percorso, radice))
        return 130
    except Exception as e:      # per esempio credenziali mancanti o richiesta rifiutata dall'API
        print("Esecuzione interrotta: %s: %s" % (type(e).__name__, e))
        print("Le conversazioni concluse sono in %s: corretto il problema, lo stesso comando riprende da lì."
              % os.path.relpath(percorso, radice))
        return 2
    scrivi_riepilogo(esito["righe"], domande=len(domande), ripetizioni=a.ripetizioni, riusate=esito["riusate"],
                     non_aperte_per_tetto_di_spesa=esito["sospese"])
    if esito["riusate"]:
        print("Conversazioni riprese dai risultati già scritti: %d." % esito["riusate"])
    if esito["sospese"]:
        print("Tetto di spesa raggiunto: %d conversazioni non aperte. Per completarle, ripetere il comando con un "
              "tetto più alto (--tetto-dollari)." % esito["sospese"])
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(principale())

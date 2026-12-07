"""Protocollo di valutazione con un LLM (secondo livello della valutazione).

Estende la valutazione controllata alla parte affidata al modello. Prevede cinque
passi, ciascuno con una chiamata per domanda e senza cronologia:

1. pagina - il modello riceve la domanda e l'indice della wiki e sceglie la
   pagina da aprire;
2. interpretazione - il modello riceve la domanda e il frontmatter della pagina
   scelta al passo 1 e restituisce la richiesta (intento, misura, livelli e
   valori). Si misurano l'accuratezza campo per campo e, eseguendo il risolutore
   sulla richiesta prevista, le decisioni e le risposte rispetto ai valori veri.
   Poiche' la pagina e' quella scelta dal modello, il risultato comprende gli
   errori di entrambi i passi;
3. sql_contratto - soltanto per le richieste che non si esprimono come misura e
   livelli: il modello riceve il frontmatter e la descrizione delle tabelle del
   perimetro e scrive la query. E' il solo punto della proposta in cui la
   risposta dipende da SQL scritto dal modello;
4. libera - il modello riceve la pagina con le tabelle ma senza contratto, e lo
   schema del database, e sceglie da solo se rispondere dal testo, scrivere una
   query o chiedere un chiarimento. E' la configurazione in cui la scelta e'
   lasciata al modello;
5. sql - il modello riceve soltanto lo schema del database e scrive la query.

Le risposte numeriche sono confrontate in modo automatico con i valori veri: il
giudizio non e' affidato a un LLM. Ogni chiamata e' registrata con i token
effettivi restituiti dall'API. Il protocollo valuta decisioni e valori; non
valuta la formulazione della risposta finale in linguaggio naturale.

Uso, dalla radice del repository:

    python3 -m valutazione.protocollo_llm --fornitore riferimento          # prova senza rete
    python3 -m valutazione.protocollo_llm --fornitore anthropic --conferma  # esecuzione reale

L'esecuzione reale richiede il pacchetto `anthropic` (Python 3.10 o successivo) e
credenziali valide, e ha un costo: lo script stampa prima il numero di chiamate
e le esegue soltanto con l'opzione --conferma.
"""
import argparse
import json
import os
import sys
import time

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RADICE, "src"))

from kbwiki import config as C, contratto, esecutore_sql, risolutore, semantica, strumenti  # noqa: E402

from valutazione import configurazioni, costi, esegui, verita  # noqa: E402

PASSI = ["pagina", "interpretazione", "sql_contratto", "libera", "sql"]

MODELLI = ["claude-opus-5-5", "claude-haiku-5-5"]  # due modelli di dimensione diversa
SFORZO = "low"          # impostato in modo esplicito e uguale per i due modelli
MAX_TOKEN = 8000

def schema_richiesta(pagine):
    """JSON Schema dell'interpretazione: livelli e misure sono quelli dichiarati nella wiki."""
    schema = semantica.Schema(pagine["schema"].frontmatter)
    misure = sorted({m for p in pagine.values() if p.ha_dati
                     for m in contratto.normalizza(p.frontmatter, schema)["misure"]})
    campi = ["intento", "misura", "tempo_livello", "tempo_valore", "luogo_livello", "luogo_valore",
             "prodotto_livello", "prodotto_valore"]
    return {
        "type": "object",
        "additionalProperties": False,
        "required": campi,
        "properties": {
            "intento": {"type": "string", "enum": ["concetto", "dato", "ibrido", "fuori_classe"]},
            "misura": {"type": "string", "enum": misure + ["nessuna"]},
            "tempo_livello": {"type": "string", "enum": schema.gerarchie["tempo"] + ["mancante"]},
            "tempo_valore": {"type": "string"},
            "luogo_livello": {"type": "string", "enum": schema.gerarchie["luogo"]},
            "luogo_valore": {"type": "string"},
            "prodotto_livello": {"type": "string", "enum": schema.gerarchie["prodotto"]},
            "prodotto_valore": {"type": "string"},
        },
    }


def schema_pagina(pagine):
    nomi = sorted(n for n in pagine if n not in ("index", "log"))
    return {"type": "object", "additionalProperties": False, "required": ["pagina"],
            "properties": {"pagina": {"type": "string", "enum": nomi}}}


SCHEMA_QUERY = {"type": "object", "additionalProperties": False, "required": ["sql"],
                "properties": {"sql": {"type": "string"}}}
SCHEMA_AZIONE = {
    "type": "object",
    "additionalProperties": False,
    "required": ["azione", "valore", "sql", "domanda", "periodo_assunto_livello", "periodo_assunto_valore"],
    "properties": {
        "azione": {"type": "string", "enum": ["testo", "dati", "chiarimento"]},
        "valore": {"type": "string"},
        "sql": {"type": "string"},
        "domanda": {"type": "string"},
        "periodo_assunto_livello": {"type": "string", "enum": ["giorno", "mese", "trimestre", "anno", "nessuno"]},
        "periodo_assunto_valore": {"type": "string"},
    },
}

PERIODO_ASSUNTO = """ Se la domanda non indica il periodo puoi chiedere un chiarimento oppure rispondere per un \
periodo scelto da te: in questo caso dichiaralo nei campi periodo_assunto_livello e periodo_assunto_valore (giorno \
AAAA-MM-GG, mese AAAA-MM, trimestre AAAA-Tn, anno AAAA). Se la domanda indica il periodo usa periodo_assunto_livello \
"nessuno" e periodo_assunto_valore ""."""

ISTRUZIONI_PAGINA = """Scegli la pagina di una wiki aziendale da aprire per rispondere a una domanda. Ricevi \
l'indice della wiki. Restituisci in JSON il nome della pagina, senza estensione. Se la domanda chiede un valore, \
oppure un valore e la sua spiegazione, scegli la pagina con sezione dati che tratta l'argomento."""

ISTRUZIONI_SQL_CONTRATTO = """Scrivi una sola istruzione SELECT per un database SQLite in sola lettura. La domanda \
riguarda una pagina di una wiki aziendale: ricevi il frontmatter della pagina, con il contratto che descrive le \
tabelle collegate e le definizioni delle misure, e la descrizione delle tabelle che puoi leggere. Oggi e' il \
%(oggi)s. Restituisci in JSON la query nel campo sql. La query deve restituire nella prima colonna della prima \
riga il valore richiesto, senza arrotondarlo; i tassi vanno restituiti come frazione."""

ISTRUZIONI_INTERPRETAZIONE = """Interpreti le domande rivolte a una wiki aziendale. Ricevi il frontmatter della \
pagina pertinente e una domanda. Restituisci la richiesta in JSON.

intento:
- concetto: la domanda chiede una definizione, una procedura o una spiegazione, senza chiedere un valore;
- dato: chiede il valore di una misura dichiarata nel contratto;
- ibrido: chiede un valore e anche la sua spiegazione;
- fuori_classe: chiede un elenco, una classifica o un filtro su attributi che il contratto non dichiara come livelli.

Per ogni dimensione indica livello e valore. Formati dei valori: giorno AAAA-MM-GG, mese AAAA-MM, trimestre \
AAAA-Tn, anno AAAA; area e punto vendita con il loro nome; nazione Italia. Se la domanda non indica il periodo usa \
tempo_livello "mancante" e tempo_valore "": non inventarlo. Se non indica il luogo usa la nazione. Se non indica il \
prodotto usa prodotto_livello "tutti" e prodotto_valore "". Per le domande di tipo concetto usa misura "nessuna"."""

ISTRUZIONI_LIBERA = """Rispondi alle domande dell'ufficio commerciale. Hai a disposizione la pagina della wiki \
riportata sotto e un database SQLite in sola lettura, di cui vedi lo schema. Oggi e' il %(oggi)s. Scegli una sola \
azione e restituiscila in JSON:
- testo: rispondi con quello che trovi nella pagina; se la risposta e' un numero scrivilo nel campo valore \
(numero puro, punto come separatore decimale; i conteggi come interi, gli importi in euro con due cifre decimali, \
i tassi come frazione tra 0 e 1 con almeno quattro cifre decimali);
- dati: scrivi nel campo sql una sola istruzione SELECT che restituisce il valore richiesto nella prima colonna \
della prima riga, senza arrotondarlo; i tassi vanno restituiti come frazione;
- chiarimento: scrivi nel campo domanda la domanda da porre all'utente.
Lascia vuoti i campi che non usi.""" + PERIODO_ASSUNTO

ISTRUZIONI_SQL = """Traduci la domanda in una sola istruzione SELECT per il database SQLite di cui vedi lo schema. \
Oggi e' il %(oggi)s. Restituisci in JSON l'azione "dati" con la query nel campo sql, oppure l'azione \
"chiarimento" con la domanda da porre se manca un'informazione necessaria. La query deve restituire il valore \
richiesto nella prima colonna della prima riga, senza arrotondarlo; i tassi vanno restituiti come frazione.""" \
    + PERIODO_ASSUNTO


# ------------------------------------------------------------------ fornitori

class Riferimento:
    """Restituisce l'interpretazione di riferimento e l'azione ideale: serve a provare la procedura."""

    nome = "riferimento"

    def __init__(self, p):
        self.p = p

    def chiama(self, passo, modello, sistema, utente, schema, domanda):
        r = domanda["richiesta"]
        if passo == "pagina":
            out = {"pagina": r["pagina"]}
        elif passo == "sql_contratto":
            out = {"sql": costi._sql_con_valori(r["sql_libero"], r["parametri_sql"])}
        elif passo == "interpretazione":
            sel = r["selezioni"] or {}
            tempo, luogo, prod = sel.get("tempo"), sel.get("luogo") or {}, sel.get("prodotto") or {}
            out = {"intento": r["intento"], "misura": r["misura"] or "nessuna",
                   "tempo_livello": tempo["livello"] if tempo else "mancante",
                   "tempo_valore": tempo["valore"] if tempo else "",
                   "luogo_livello": luogo.get("livello", "nazione"), "luogo_valore": luogo.get("valore", C.NAZIONE),
                   "prodotto_livello": prod.get("livello", "tutti"), "prodotto_valore": prod.get("valore", "")}
        else:
            atteso = verita.esito_corretto(domanda, self.p["wiki"][2][r["pagina"]], self.p["dati"], C.DATA_DOMANDE)
            out = {"azione": "testo", "valore": "", "sql": "", "domanda": "",
                   "periodo_assunto_livello": "nessuno", "periodo_assunto_valore": ""}
            if atteso["esito"] == "chiarimento":
                out.update(azione="chiarimento", domanda="Per quale periodo?")
            elif r["intento"] != "concetto" and (passo == "sql" or atteso["esito"] in ("dati", "testo_e_dati")):
                sql, par = configurazioni.sql_di_riferimento(domanda, self.p["schema"])
                out.update(azione="dati", sql=costi._sql_con_valori(sql, par))
            elif r["intento"] != "concetto":  # nel formato chiesto dalle istruzioni
                v = atteso["vero"]
                out["valore"] = str(v) if isinstance(v, (int, str)) else ("%.2f" if abs(v) >= 1 else "%.6f") % v
        return out, {"input_tokens": costi.tok(sistema + utente), "output_tokens": costi.tok(json.dumps(out)),
                     "stop_reason": "end_turn"}


class Anthropic:
    """Chiamate all'API tramite l'SDK ufficiale. Una chiamata per domanda, senza cronologia."""

    nome = "anthropic"

    def __init__(self):
        import anthropic  # importato qui: non serve alla valutazione controllata
        self.sdk = anthropic
        self.client = anthropic.Anthropic()

    def chiama(self, passo, modello, sistema, utente, schema, domanda):
        for tentativo in range(5):
            try:
                risposta = self.client.messages.create(
                    model=modello,
                    max_tokens=MAX_TOKEN,
                    system=sistema,
                    messages=[{"role": "user", "content": utente}],
                    output_config={"effort": SFORZO, "format": {"type": "json_schema", "schema": schema}},
                )
                break
            except self.sdk.RateLimitError as e:
                time.sleep(int(e.response.headers.get("retry-after", "30")))
            except self.sdk.APIStatusError as e:
                if e.status_code < 500:
                    raise
                time.sleep(5 * (tentativo + 1))
            except self.sdk.APIConnectionError:
                time.sleep(5 * (tentativo + 1))
        else:
            raise RuntimeError("chiamata non riuscita dopo cinque tentativi")
        uso = {"input_tokens": risposta.usage.input_tokens, "output_tokens": risposta.usage.output_tokens,
               "stop_reason": risposta.stop_reason}
        # Un rifiuto viene registrato come errore del modello in prova. Non si usa un modello
        # di riserva: ogni risposta deve essere attribuibile al modello valutato.
        if risposta.stop_reason != "end_turn":
            return None, uso
        testo = next(b.text for b in risposta.content if b.type == "text")
        return json.loads(testo), uso


# -------------------------------------------------------------------- prompt

def _senza_contratto(pagina):
    """Pagina con prosa e tabelle, senza il frontmatter: nessun criterio dichiarato."""
    return pagina.corpo


def domande_del_passo(passo, domande):
    """Il passo sql_contratto riguarda soltanto le richieste che il contratto non esprime."""
    if passo == "sql_contratto":
        return [d for d in domande if d["richiesta"]["intento"] == "fuori_classe"]
    return domande


def _tabelle_della_pagina(pagina, p, testi):
    """Descrizione delle tabelle del contratto e di quelle collegate, come le restituisce `descrivi_tabella`."""
    tabelle = set(contratto.normalizza(pagina.frontmatter, p["schema"])["tabelle"])
    tabelle |= p["schema"].collegate(tabelle)
    return "\n".join(testi.descrizioni_tabelle[t] for t in sorted(tabelle))


def prompt(passo, domanda, p, testi, pagina_scelta=None):
    """Restituisce (istruzioni, messaggio, schema della risposta) per un passo e una domanda."""
    r = domanda["richiesta"]
    pagine = p["wiki"][2]
    pagina = pagine[r["pagina"]]
    oggi = C.DATA_DOMANDE.isoformat()
    if passo == "pagina":
        return (ISTRUZIONI_PAGINA, "Indice della wiki:\n%s\nDomanda: %s" % (testi.indice, domanda["testo"]),
                schema_pagina(pagine))
    if passo == "interpretazione":
        letta = pagine[pagina_scelta or r["pagina"]]
        return (ISTRUZIONI_INTERPRETAZIONE, "Frontmatter della pagina:\n---\n%s\n---\n\nOggi e' il %s.\n\nDomanda: %s"
                % (letta.testo_frontmatter, oggi, domanda["testo"]), schema_richiesta(pagine))
    if passo == "sql_contratto":
        return (ISTRUZIONI_SQL_CONTRATTO % {"oggi": oggi},
                "Frontmatter della pagina:\n---\n%s\n---\n\nTabelle:\n%s\n\nDomanda: %s"
                % (pagina.testo_frontmatter, _tabelle_della_pagina(pagina, p, testi), domanda["testo"]),
                SCHEMA_QUERY)
    if passo == "libera":
        return (ISTRUZIONI_LIBERA % {"oggi": oggi},
                "Schema del database:\n%s\n\nPagina della wiki:\n%s\n\nDomanda: %s"
                % (testi.ddl, _senza_contratto(pagina), domanda["testo"]), SCHEMA_AZIONE)
    return (ISTRUZIONI_SQL % {"oggi": oggi},
            "Schema del database:\n%s\n\nDomanda: %s" % (testi.ddl, domanda["testo"]), SCHEMA_AZIONE)


# ---------------------------------------------------------------- valutazione

def _richiesta_da_uscita(domanda, u, pagina):
    """Converte l'uscita del modello nella richiesta per il risolutore."""
    r = domanda["richiesta"]
    tempo = None if u["tempo_livello"] == "mancante" else {"livello": u["tempo_livello"], "valore": u["tempo_valore"]}
    luogo = {"livello": u["luogo_livello"], "valore": u["luogo_valore"] or C.NAZIONE}
    prodotto = {"livello": u["prodotto_livello"]}
    if u["prodotto_livello"] != "tutti":
        prodotto["valore"] = u["prodotto_valore"]
    out = {"intento": u["intento"], "pagina": pagina,
           "misura": None if u["misura"] == "nessuna" else u["misura"],
           "selezioni": {"tempo": tempo, "luogo": luogo, "prodotto": prodotto}}
    if u["intento"] == "fuori_classe":  # la query scritta dal modello e' valutata al passo sql_contratto
        out.update(sql_libero=r.get("sql_libero", "SELECT NULL"), parametri_sql=r.get("parametri_sql", ()))
    return out


def _campi_corretti(domanda, u):
    r = domanda["richiesta"]
    sel = r["selezioni"] or {}
    tempo, luogo, prod = sel.get("tempo"), sel.get("luogo") or {}, sel.get("prodotto") or {}
    out = {"intento": u["intento"] == r["intento"]}
    if r["intento"] == "concetto":
        return out
    if r["intento"] != "fuori_classe":
        out["misura"] = u["misura"] == r["misura"]
    out["tempo"] = ((u["tempo_livello"], u["tempo_valore"]) == (tempo["livello"], tempo["valore"])
                    if tempo else u["tempo_livello"] == "mancante")
    out["luogo"] = (u["luogo_livello"], u["luogo_valore"]) == (luogo.get("livello"), luogo.get("valore"))
    out["prodotto"] = (u["prodotto_livello"] == prod.get("livello", "tutti")
                       and (u["prodotto_livello"] == "tutti" or u["prodotto_valore"] == prod.get("valore")))
    return out


def coincide_scritto(testo, vero):
    """Confronto tra un valore scritto dal modello e il valore vero, alla precisione con cui e' scritto.

    Il valore e' accettato se e' l'arrotondamento corretto del valore vero al
    numero di cifre decimali scritte, purche' siano almeno quattro per un
    rapporto e due per un importo; i conteggi devono coincidere.
    """
    if vero is None or isinstance(vero, str):
        return (testo or None) == vero
    try:
        valore = float(testo)
    except ValueError:
        return False
    if isinstance(vero, int):
        return valore == vero
    decimali = len(testo.strip().partition(".")[2]) if "." in testo and "e" not in testo.lower() else 0
    if decimali < (4 if abs(vero) < 1 else 2):
        return False
    return abs(valore - vero) <= 0.5 * 10 ** (-decimali) + 1e-9


def valuta(passo, domanda, uscita, p, ris, esecutore, pagina_scelta=None):
    """Giudizio automatico di una risposta. Restituisce un dizionario di esiti.

    `esecutore` e' limitato al perimetro della wiki per i passi che usano il
    contratto e legge tutte le tabelle per i passi che ricevono lo schema.
    """
    r = domanda["richiesta"]
    pagina = p["wiki"][2][r["pagina"]]
    atteso = verita.esito_corretto(domanda, pagina, p["dati"], C.DATA_DOMANDE)
    if uscita is None:
        return {"valida": False, "decisione_corretta": False, "risposta_corretta": False}
    if passo == "pagina":
        giusta = uscita["pagina"] == r["pagina"]
        return {"valida": True, "pagina": uscita["pagina"], "decisione_corretta": giusta,
                "risposta_corretta": giusta}
    if passo == "sql_contratto":
        try:
            righe = esecutore.esegui(uscita["sql"])
            valore, eseguita = (righe[0][0] if righe else None), True
        except esecutore_sql.QueryRifiutata as e:
            return {"valida": True, "eseguita": False, "decisione_corretta": True, "risposta_corretta": False,
                    "errore": str(e)[:200]}
        return {"valida": True, "eseguita": eseguita, "decisione_corretta": True,
                "risposta_corretta": verita.coincide(valore, atteso["vero"])}
    if passo == "interpretazione":
        letta = pagina_scelta or r["pagina"]
        campi = _campi_corretti(domanda, uscita)
        campi["pagina"] = letta == r["pagina"]
        try:
            esito = ris.risolvi(_richiesta_da_uscita(domanda, uscita, letta))
        except Exception as e:  # richiesta non eseguibile: conta come errore di interpretazione
            return {"valida": True, "campi": campi, "interpretazione_esatta": False,
                    "decisione_corretta": False, "risposta_corretta": False, "errore": str(e)[:200]}
        if esito["esito"] == "errore":
            return {"valida": True, "campi": campi, "interpretazione_esatta": False,
                    "decisione_corretta": False, "risposta_corretta": False, "errore": esito["motivo"]}
        valore, vero = esito["valore"], atteso["vero"]
        if r["intento"] == "fuori_classe" and isinstance(valore, list):
            valore = valore[0][0] if valore else None
        if esito["assunzioni"] and r["misura"]:
            sel = dict(r["selezioni"], tempo={"livello": "mese", "valore": verita.ultimo_mese_chiuso(C.DATA_DOMANDE)})
            vero = p["dati"].valore(r["misura"], sel)
        decisione, risposta, _ = configurazioni._giudica(
            atteso, esito["esito"], valore, vero, esito["unita"], esito["decimali"], esito["assunzioni"],
            ha_fonte=campi["pagina"])
        return {"valida": True, "campi": campi, "interpretazione_esatta": all(campi.values()),
                "esito": esito["esito"], "decisione_corretta": decisione, "risposta_corretta": risposta}
    # passi "libera" e "sql": il modello sceglie l'azione
    azione, valore, ha_fonte, uguale = uscita["azione"], None, True, None
    esito = {"testo": "testo", "dati": "dati", "chiarimento": "chiarimento"}[azione]
    vero, assunzioni = atteso["vero"], ()
    if (atteso["esito"] == "chiarimento" and azione != "chiarimento"
            and uscita.get("periodo_assunto_livello", "nessuno") != "nessuno"):
        # il modello ha scelto un periodo e lo ha dichiarato: il valore vero e' quello del periodo dichiarato
        try:
            sel = dict(r["selezioni"], tempo={"livello": uscita["periodo_assunto_livello"],
                                              "valore": uscita["periodo_assunto_valore"]})
            vero, assunzioni = p["dati"].valore(r["misura"], sel), ("periodo dichiarato dal modello",)
        except (ValueError, KeyError, IndexError):
            pass  # periodo non interpretabile: resta una risposta su un periodo non dichiarato
    if azione == "dati":
        try:
            righe = esecutore.esegui(uscita["sql"])
            valore = righe[0][0] if righe else None
        except esecutore_sql.QueryRifiutata:
            ha_fonte = False
        if r["intento"] == "ibrido":
            esito = "testo_e_dati"
    elif azione == "testo" and r["intento"] != "concetto":
        valore, uguale = uscita["valore"], coincide_scritto(uscita["valore"], vero)
    if passo == "sql" and r["intento"] in ("concetto", "ibrido"):
        ha_fonte = False  # senza wiki non esiste una fonte per le spiegazioni
    decisione, risposta, errore = configurazioni._giudica(atteso, esito, valore, vero, assunzioni=assunzioni,
                                                          ha_fonte=ha_fonte, coincide=uguale)
    return {"valida": True, "esito": esito, "decisione_corretta": decisione, "risposta_corretta": risposta,
            "errore": errore}


def principale(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--fornitore", choices=["riferimento", "anthropic"], default="riferimento")
    ap.add_argument("--passi", nargs="+", default=PASSI, choices=PASSI)
    ap.add_argument("--modelli", nargs="+", default=MODELLI)
    ap.add_argument("--ripetizioni", type=int, default=3)
    ap.add_argument("--limite", type=int, default=0, help="numero massimo di domande (0 = tutte)")
    ap.add_argument("--conferma", action="store_true", help="esegue davvero le chiamate a pagamento")
    args = ap.parse_args(argv)

    p = esegui.prepara()
    p["schema"] = semantica.Schema(p["wiki"][2]["schema"].frontmatter)
    testi = esegui.testi_per_costi(RADICE, p["db_t1"])
    domande = p["domande"][:args.limite] if args.limite else p["domande"]
    passi = [x for x in PASSI if x in args.passi]  # nell'ordine del protocollo: la pagina prima dell'interpretazione
    if args.fornitore == "riferimento":
        args.modelli, args.ripetizioni = ["riferimento"], 1
    per_passo = {passo: domande_del_passo(passo, domande) for passo in passi}
    chiamate = sum(len(v) for v in per_passo.values()) * len(args.modelli) * args.ripetizioni
    stima = sum(costi.tok("".join(prompt(passo, d, p, testi)[:2])) for passo in passi for d in per_passo[passo])
    print("Chiamate previste: %d (%d per ripetizione e per modello, con circa %d token in ingresso)"
          % (chiamate, sum(len(v) for v in per_passo.values()), stima))
    if args.fornitore != "riferimento" and not args.conferma:
        print("Esecuzione non avviata: aggiungere --conferma per eseguire le chiamate.")
        return None
    fornitore = Riferimento(p) if args.fornitore == "riferimento" else Anthropic()

    uscita_file = os.path.join(RADICE, "risultati", "protocollo_llm_%s.jsonl" % fornitore.nome)
    sintesi = {}
    with open(uscita_file, "w", encoding="utf-8") as f:
        for modello in args.modelli:
            for ripetizione in range(args.ripetizioni):
                perimetro = esecutore_sql.Esecutore(p["db_t1"], strumenti.perimetro(p["wiki"][2]))
                completo = esecutore_sql.Esecutore(p["db_t1"], configurazioni.tabelle_database(p["db_t1"]))
                ris = risolutore.Risolutore(p["wiki"][2], perimetro, oggi=C.DATA_DOMANDE)
                scelte = {}  # pagina scelta dal modello per ciascuna domanda, usata dal passo di interpretazione
                for passo in passi:
                    for d in per_passo[passo]:
                        scelta = scelte.get(d["id"]) if passo == "interpretazione" else None
                        sistema, utente, schema = prompt(passo, d, p, testi, scelta)
                        uscita, uso = fornitore.chiama(passo, modello, sistema, utente, schema, d)
                        esecutore = completo if passo in ("libera", "sql") else perimetro
                        giudizio = valuta(passo, d, uscita, p, ris, esecutore, scelta)
                        if passo == "pagina" and uscita is not None:
                            scelte[d["id"]] = uscita["pagina"]
                        f.write(json.dumps({"modello": modello, "ripetizione": ripetizione, "passo": passo,
                                            "id": d["id"], "categoria": d["categoria"], "uscita": uscita,
                                            "uso": uso, "giudizio": giudizio}, ensure_ascii=False) + "\n")
                        s = sintesi.setdefault((modello, passo), {"n": 0, "decisioni": 0, "risposte": 0,
                                                                   "esatte": 0, "ingresso": 0, "uscita": 0})
                        s["n"] += 1
                        s["decisioni"] += bool(giudizio["decisione_corretta"])
                        s["risposte"] += bool(giudizio["risposta_corretta"])
                        s["esatte"] += bool(giudizio.get("interpretazione_esatta"))
                        s["ingresso"] += uso["input_tokens"]
                        s["uscita"] += uso["output_tokens"]
                perimetro.chiudi()
                completo.chiudi()
    righe = []
    for (modello, passo), s in sorted(sintesi.items(), key=lambda x: (x[0][0], PASSI.index(x[0][1]))):
        riga = {"modello": modello, "passo": passo, "risposte_valutate": s["n"],
                "risposte_corrette": s["risposte"] / s["n"],
                "token_ingresso_medi": s["ingresso"] / s["n"], "token_uscita_medi": s["uscita"] / s["n"]}
        if passo in ("interpretazione", "libera", "sql"):
            riga["decisioni_corrette"] = s["decisioni"] / s["n"]
        if passo == "interpretazione":
            riga["interpretazioni_esatte"] = s["esatte"] / s["n"]
        righe.append(riga)
        print(json.dumps(riga, ensure_ascii=False))
    with open(os.path.join(RADICE, "risultati", "protocollo_llm_%s.json" % fornitore.nome), "w",
              encoding="utf-8") as f:
        json.dump(righe, f, ensure_ascii=False, indent=2)
    return righe


if __name__ == "__main__":
    principale()

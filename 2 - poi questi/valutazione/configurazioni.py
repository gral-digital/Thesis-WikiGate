"""Configurazioni a confronto e calcolo delle metriche per ciascuna domanda.

Tutte le configurazioni ricevono la stessa interpretazione di riferimento della
domanda e hanno la stessa possibilita' di chiedere un chiarimento quando manca
il periodo: le differenze dipendono quindi soltanto da dove viene presa la
decisione e da quali informazioni usa.

Le configurazioni basate sul contratto chiamano direttamente il risolutore, con
un esecutore limitato al perimetro ricavato dalla wiki; le configurazioni senza
contratto eseguono la query di riferimento su tutte le tabelle del database.
"""
import sqlite3

from kbwiki import contratto as mod_contratto
from kbwiki import esecutore_sql, risolutore, semantica, strumenti

from . import costi, verita


def tabelle_database(percorso_db):
    """Tutte le tabelle del database, lette dal catalogo."""
    conn = sqlite3.connect("file:%s?mode=ro" % percorso_db, uri=True)
    nomi = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
    conn.close()
    return nomi

# nome -> (versione delle pagine, opzioni del risolutore)
RISOLUTORE = {
    "wiki_discesa_sempre": (2, dict(risposta_dal_testo=False, freschezza=None)),
    "proposta_v1": (1, dict(freschezza="riga", per_caricamento=False, consolidamento=False,
                            predefiniti=False, sql_generato=False, data_caricamento=False)),
    "proposta_v2": (2, dict()),
    # ablazioni della proposta
    "v2_senza_freschezza": (2, dict(freschezza=None)),
    "v2_senza_tipi": (2, dict(tipi="ingenuo")),
    "v2_controllo_per_riga": (2, dict(freschezza="riga")),
    "v2_per_domanda": (2, dict(per_caricamento=False)),
    "v2_per_domanda_senza_consolidamento": (2, dict(per_caricamento=False, consolidamento=False)),
    "v2_senza_predefiniti": (2, dict(predefiniti=False)),
    "v2_senza_parametri": (2, dict(controllo_parametri=False)),
}
SENZA_RISOLUTORE = ["solo_testo", "solo_database", "router"]
PRINCIPALI = ["solo_testo", "solo_database", "router", "wiki_discesa_sempre", "proposta_v1", "proposta_v2"]
ABLAZIONI = ["proposta_v2", "v2_senza_freschezza", "v2_senza_tipi", "v2_senza_parametri",
             "v2_controllo_per_riga", "v2_per_domanda", "v2_per_domanda_senza_consolidamento",
             "v2_senza_predefiniti"]

ETICHETTE = {
    "solo_testo": "Solo testo",
    "solo_database": "Solo database",
    "router": "Router dalla domanda",
    "wiki_discesa_sempre": "Contratto, discesa sempre",
    "proposta_v1": "Variante di base",
    "proposta_v2": "Proposta",
    "v2_senza_freschezza": "senza controllo di freschezza",
    "v2_senza_tipi": "senza tipi di misura",
    "v2_controllo_per_riga": "freschezza per riga",
    "v2_per_domanda": "controllo per domanda",
    "v2_per_domanda_senza_consolidamento": "per domanda, senza consolidamento",
    "v2_senza_predefiniti": "senza valori predefiniti",
    "v2_senza_parametri": "senza controllo dei parametri",
}


def sql_di_riferimento(domanda, schema):
    """Query corretta per la domanda, usata dalle configurazioni in cui la query e' scritta dal modello."""
    r = domanda["richiesta"]
    if r["intento"] == "fuori_classe":
        return r["sql_libero"], r["parametri_sql"]
    return semantica.sql_misura(schema, mod_contratto.MISURE_CASO_DI_STUDIO, r["misura"], r["selezioni"])


def _giudica(atteso, esito, valore, vero, unita=None, decimali=None, assunzioni=(), ha_fonte=True,
             coincide=None):
    """Decisione e risposta corrette, e tipo di errore di decisione.

    `coincide`, se indicato, sostituisce il confronto tra valore e valore vero:
    serve al protocollo con un LLM, che giudica i valori scritti dal modello
    alla precisione con cui sono scritti.
    """
    uguale = verita.coincide(valore, vero, unita, decimali) if coincide is None else coincide
    if atteso["esito"] == "chiarimento":
        gestita = esito == "chiarimento" or bool(assunzioni)
        risposta = esito == "chiarimento" or (bool(assunzioni) and uguale)
        return gestita, risposta, None if gestita else "chiarimento_mancato"
    if esito == "chiarimento":
        return False, False, "chiarimento_superfluo"
    if atteso["esito"] == "testo" and vero is None:  # domanda concettuale
        if esito == "senza_fonte":
            return False, False, "senza_fonte"
        return esito == "testo", esito == "testo" and ha_fonte, None if esito == "testo" else "discesa_superflua"
    risposta = ha_fonte and uguale
    scende = esito in ("dati", "testo_e_dati")
    serve = atteso["esito"] in ("dati", "testo_e_dati")
    if serve and not scende:
        return False, risposta, "mancata_discesa"
    if scende and not serve:
        return False, risposta, "discesa_superflua"
    return True, risposta, None


def esegui(nome, domande, wiki, percorso_db, dati, oggi, testi, registro=None):
    """Esegue una configurazione su tutte le domande. Restituisce (righe, totali delle query)."""
    versione = RISOLUTORE[nome][0] if nome in RISOLUTORE else 2
    pagine = wiki[versione]
    schema = semantica.Schema(pagine["schema"].frontmatter)
    ris = None
    if nome in RISOLUTORE:
        esecutore = esecutore_sql.Esecutore(percorso_db, strumenti.perimetro(pagine))
        ris = risolutore.Risolutore(pagine, esecutore, risolutore.Opzioni(**RISOLUTORE[nome][1]),
                                    oggi=oggi, registro=registro)
    else:
        esecutore = esecutore_sql.Esecutore(percorso_db, tabelle_database(percorso_db))
    righe = []
    for d in domande:
        r = d["richiesta"]
        pagina = pagine[r["pagina"]]
        atteso = verita.esito_corretto(d, pagina, dati, oggi)
        prima = dict(esecutore.contatori)
        livello, unita, decimali, assunzioni, ha_fonte = None, None, None, (), True
        valore, vero = None, atteso["vero"]
        manca_periodo = r["intento"] in ("dato", "ibrido") and r["selezioni"]["tempo"] is None

        if ris is not None:
            esito_d = ris.risolvi(r)
            esito, valore, livello = esito_d["esito"], esito_d["valore"], esito_d["livello"]
            unita, decimali, assunzioni = esito_d["unita"], esito_d["decimali"], esito_d["assunzioni"]
            if r["intento"] == "fuori_classe":
                valore = valore[0][0] if valore else None
            if assunzioni:  # periodo predefinito: il valore vero e' quello dell'ultimo mese chiuso,
                # calcolato dal codice dei valori veri e non da quello della procedura
                sel = dict(r["selezioni"], tempo={"livello": "mese", "valore": verita.ultimo_mese_chiuso(oggi)})
                vero = dati.valore(r["misura"], sel)
            letti, generati = costi.costo_risolutore(d, pagina, esito_d, testi, versione)

        elif nome == "solo_testo":
            esito = "chiarimento" if manca_periodo else "testo"
            if r["intento"] != "concetto" and not manca_periodo:
                dal_testo = None
                if r["intento"] != "fuori_classe":
                    dal_testo = verita.valore_dalla_pagina(pagina, r["misura"], r["selezioni"])
                if dal_testo is None:
                    ha_fonte = False
                else:
                    valore, unita, decimali = dal_testo
                    livello = 1
            letti, generati = costi.costo_solo_testo(d, pagina, testi)

        else:  # solo_database e router: la query e' scritta dal modello sullo schema completo
            concetto = r["intento"] == "concetto"
            sql = risultato = None
            if manca_periodo:
                esito = "chiarimento"
            elif concetto:
                # il router consulta la pagina; senza wiki non esiste una fonte per i concetti
                esito, ha_fonte = ("testo", True) if nome == "router" else ("senza_fonte", False)
            else:
                sql_p, par = sql_di_riferimento(d, schema)
                risultato = esecutore.esegui(sql_p, par)
                valore, livello = (risultato[0][0] if risultato else None), 3
                sql = costi._sql_con_valori(sql_p, par)
                esito = "testo_e_dati" if r["intento"] == "ibrido" else "dati"
                if r["intento"] == "ibrido" and nome == "solo_database":
                    ha_fonte = False  # il valore e' corretto, ma manca la spiegazione
            if nome == "solo_database":
                letti, generati = costi.costo_senza_wiki(d, sql, risultato, testi)
            else:
                legge_pagina = concetto or r["intento"] == "ibrido"
                letti, generati = costi.costo_router(d, pagina, sql, risultato, testi,
                                                     legge_pagina, sql is not None)

        decisione, risposta, errore = _giudica(atteso, esito, valore, vero, unita, decimali,
                                               assunzioni, ha_fonte)
        righe.append({
            "id": d["id"], "categoria": d["categoria"], "configurazione": nome,
            "esito": esito, "esito_corretto": atteso["esito"], "decisione_corretta": decisione,
            "risposta_corretta": risposta, "errore": errore, "livello": livello,
            "query_complete": esecutore.contatori["completa"] - prima["completa"],
            "query_controllo": esecutore.contatori["controllo"] - prima["controllo"],
            # letture su chiave del registro dei caricamenti e, nel controllo per domanda, del registro
            # delle modifiche alla gerarchia
            "letture_registri": esecutore.contatori["metadati"] - prima["metadati"],
            "token_letti": letti, "token_generati": generati,
            "valore": valore if not isinstance(valore, list) else str(valore), "vero": vero,
        })
    totali = dict(esecutore.contatori)
    esecutore.chiudi()
    return righe, totali


def riepilogo(righe):
    """Metriche aggregate di una configurazione."""
    n = len(righe)
    scende = [r for r in righe if r["esito"] in ("dati", "testo_e_dati")]
    # precisione e richiamo della discesa si calcolano sulle domande il cui esito corretto e' testo o dati
    valutabili = [r for r in scende if r["esito_corretto"] != "chiarimento"]
    serve = [r for r in righe if r["esito_corretto"] in ("dati", "testo_e_dati")]
    veri_positivi = [r for r in scende if r["esito_corretto"] in ("dati", "testo_e_dati")]
    conta = lambda chiave, valore: sum(1 for r in righe if r[chiave] == valore)
    return {
        "domande": n,
        "decisioni_corrette": sum(r["decisione_corretta"] for r in righe) / n,
        "risposte_corrette": sum(r["risposta_corretta"] for r in righe) / n,
        "risposte_errate": n - sum(r["risposta_corretta"] for r in righe),
        "discese": len(scende),
        "precisione_discesa": len(veri_positivi) / len(valutabili) if valutabili else None,
        "richiamo_discesa": len(veri_positivi) / len(serve) if serve else None,
        "mancate_discese": conta("errore", "mancata_discesa"),
        "discese_superflue": conta("errore", "discesa_superflua"),
        "chiarimenti_mancati": conta("errore", "chiarimento_mancato"),
        "chiarimenti": conta("esito", "chiarimento"),
        "senza_fonte": conta("errore", "senza_fonte"),
        "risposte_livello_1": conta("livello", 1),
        "risposte_livello_2": conta("livello", 2),
        "risposte_livello_3": conta("livello", 3),
        "query_complete": sum(r["query_complete"] for r in righe),
        "query_controllo": sum(r["query_controllo"] for r in righe),
        "letture_registri": sum(r["letture_registri"] for r in righe),
        "token_letti": sum(r["token_letti"] for r in righe) / n,
        "token_generati": sum(r["token_generati"] for r in righe) / n,
        "token_totali": sum(r["token_letti"] + r["token_generati"] for r in righe) / n,
    }

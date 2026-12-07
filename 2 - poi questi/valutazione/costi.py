"""Modello dei costi: token letti e generati dal modello in ciascuna configurazione.

I token sono stimati con il rapporto convenzionale di quattro caratteri per
token, applicato ai testi realmente scambiati (domanda, indice, frontmatter,
pagina, skill, definizioni degli strumenti, schema del database, chiamate agli
strumenti, query e risultati). La stima serve al confronto tra configurazioni,
non alla misura assoluta: la misura con i token effettivi e' prevista dal
protocollo con un LLM.

Che cosa entra nel contesto dipende dalla configurazione:
- tutte le configurazioni che usano la wiki leggono l'indice per scegliere la
  pagina, e hanno nel contesto le definizioni degli strumenti che usano;
- nella proposta (versione 2) i controlli sono eseguiti dallo strumento
  `risolvi`: il modello legge il frontmatter, genera la richiesta e legge
  l'esito; le query di controllo non entrano nel contesto;
- nella variante di base (versione 1) il modello legge l'intera pagina e scrive
  esso stesso la query di controllo e la query di discesa;
- senza wiki il modello legge lo schema completo del database.
"""
import json
import re

from kbwiki import genera_dati, strumenti

REGOLE_ROUTER = (
    "Regole di instradamento, applicate alla sola domanda.\n"
    "1. Definizione, procedura o spiegazione: consulta i documenti.\n"
    "2. Quantità o indicatore riferito a un periodo e a un luogo: interroga il database.\n"
    "3. Quantità con richiesta di spiegazione: consulta entrambe le fonti.\n"
    "4. Se manca il periodo, chiedi un chiarimento.\n")

# strumenti le cui definizioni sono nel contesto di ciascuna configurazione
STRUMENTI_DI = {
    2: ("leggi_pagina", "risolvi", "esegui_query", "descrivi_tabella"),
    1: ("leggi_pagina", "esegui_query", "descrivi_tabella"),
    "solo_testo": ("leggi_pagina",),
    "solo_database": ("esegui_query",),
    "router": ("leggi_pagina", "esegui_query"),
}


def tok(testo):
    return (len(testo) + 3) // 4


def definizione(nome):
    """Definizione di uno strumento, nella forma in cui viene passata al modello."""
    s = strumenti.SCHEMI[nome]
    return json.dumps({"name": nome, "description": s["descrizione"], "input_schema": s["argomenti"]},
                      ensure_ascii=False)


def tok_strumenti(chiave):
    return sum(tok(definizione(n)) for n in STRUMENTI_DI[chiave])


def schema_ddl(colonne_extra=0):
    """Testo dello schema del database (istruzioni CREATE TABLE), con colonne sintetiche aggiuntive.

    Le colonne aggiuntive simulano uno schema aziendale piu' grande: tabelle da
    venti colonne con nomi e tipi verosimili. Le tabelle sono aggiunte soltanto
    a questo testo, cioe' allo schema che il modello legge, non al database.
    """
    tabelle = [t.strip() for t in re.findall(r"CREATE TABLE.*?\);", genera_dati.SCHEMA_SQL, flags=re.S)]
    nomi = ["codice", "descrizione", "stato", "data_creazione", "data_modifica", "utente_modifica",
            "importo_netto", "importo_lordo", "aliquota_iva", "valuta", "note", "riferimento_esterno",
            "priorita", "canale", "quantita_prevista", "quantita_effettiva", "magazzino_id",
            "fornitore_id", "cliente_id", "responsabile_id"]
    tipi = ["TEXT", "TEXT", "TEXT", "TEXT", "TEXT", "TEXT", "REAL", "REAL", "REAL", "TEXT", "TEXT", "TEXT",
            "INTEGER", "TEXT", "INTEGER", "INTEGER", "INTEGER", "INTEGER", "INTEGER", "INTEGER"]
    i = 0
    while colonne_extra > 0:
        n = min(20, colonne_extra)
        i += 1
        righe = ["    %s %s" % (nomi[j], tipi[j]) for j in range(n)]
        tabelle.append("CREATE TABLE anagrafica_%03d (\n%s\n);" % (i, ",\n".join(righe)))
        colonne_extra -= n
    return "\n".join(tabelle)


def conta_colonne(ddl):
    return sum(1 for riga in ddl.split("\n") if riga.startswith("    "))


COLONNE_PER_PAGINA = 40  # nell'analisi di sensibilita': una pagina con dati ogni due tabelle da venti colonne


def indice_esteso(indice, colonne_extra=0):
    """Indice della wiki quando lo schema cresce: una riga per ogni nuova pagina con sezione dati.

    Se il database ha piu' tabelle, anche la wiki ha piu' pagine e il suo indice
    si allunga. L'analisi assume una pagina con dati ogni quaranta colonne
    aggiunte, cioe' ogni due tabelle sintetiche.
    """
    righe = [indice.rstrip("\n")]
    for i in range(colonne_extra // COLONNE_PER_PAGINA):
        righe.append("- [[argomento-%03d]] — andamento per periodo e area, con sezione dati "
                     "(anagrafica_%03d, anagrafica_%03d)" % (i + 1, 2 * i + 1, 2 * i + 2))
    return "\n".join(righe) + "\n"


def _json(o):
    return json.dumps(o, ensure_ascii=False, default=str)


def _sql_con_valori(sql, parametri):
    """Testo della query come la scriverebbe il modello, con i valori al posto dei segnaposto."""
    for p in parametri:
        sql = sql.replace("?", repr(p) if not isinstance(p, str) else "'%s'" % p, 1)
    return sql


class Testi:
    """Testi fissi che entrano nei conteggi."""

    def __init__(self, skill_v2, skill_v1, ddl, descrizioni_tabelle, query_verificate, indice):
        self.skill_v2 = skill_v2
        self.skill_v1 = skill_v1
        self.ddl = ddl
        self.descrizioni_tabelle = descrizioni_tabelle   # {tabella: testo}
        self.query_verificate = query_verificate         # {misura: testo del file .sql}
        self.indice = indice                             # testo di index.md


def _descrizione_contratto(pagina, testi):
    fm = pagina.frontmatter
    tabelle = fm["contratto"]["tabelle"] if "contratto" in fm else fm["dati"]["tabelle"]
    return "\n".join(testi.descrizioni_tabelle[t] for t in tabelle)


def costo_risolutore(domanda, pagina, esito, testi, versione):
    """Token (letti, generati) per le configurazioni basate sul contratto."""
    r = domanda["richiesta"]
    letti = tok(domanda["testo"]) + tok(testi.indice) + tok_strumenti(versione)
    generati = 0
    if not pagina.ha_dati:
        return letti + tok(pagina.testo_completo), 0
    if versione == 2:
        letti += tok(pagina.testo_frontmatter) + tok(testi.skill_v2)
        if r["intento"] == "concetto":
            return letti + tok(pagina.prosa), 0
        if r["intento"] == "fuori_classe":
            letti += tok(_descrizione_contratto(pagina, testi)) + tok(_json(esito["valore"]))
            return letti, tok(_sql_con_valori(r["sql_libero"], r["parametri_sql"]))
        generati += tok(_json({"pagina": r["pagina"], "misura": r["misura"], "selezioni": r["selezioni"]}))
        letti += tok(_json({k: esito.get(k) for k in
                            ("esito", "valore", "fonte", "al", "livello", "assunzioni", "motivo",
                             "alternative")}))
        if r["intento"] == "ibrido":
            letti += tok(pagina.prosa)
        return letti, generati
    # versione 1: il modello legge la pagina intera ed esegue i controlli
    letti += tok(pagina.testo_completo) + tok(testi.skill_v1)
    if r["intento"] == "fuori_classe":
        letti += tok(_descrizione_contratto(pagina, testi)) + tok(_json(esito["valore"]))
        return letti, tok(_sql_con_valori(r["sql_libero"], r["parametri_sql"]))
    for evento in esito["traccia"]:
        if evento[0] == "controllo":
            generati += tok(_sql_con_valori(evento[1], evento[3]))
            letti += tok(_json(evento[2]))
        elif evento[0] == "discesa":
            letti += tok(testi.query_verificate.get(r["misura"], "")) + tok(_json(evento[2]))
            generati += tok(_sql_con_valori(evento[1], evento[4]))
    return letti, generati


def costo_solo_testo(domanda, pagina, testi):
    return (tok(domanda["testo"]) + tok(testi.indice) + tok_strumenti("solo_testo")
            + tok(pagina.testo_completo)), 0


def costo_senza_wiki(domanda, sql, risultato, testi):
    """Agente Text-to-SQL con lo schema completo nel contesto."""
    letti = tok(domanda["testo"]) + tok(testi.ddl) + tok_strumenti("solo_database")
    if sql is None:
        return letti, 0
    return letti + tok(_json(risultato)), tok(sql)


def costo_router(domanda, pagina, sql, risultato, testi, legge_pagina, legge_db):
    letti, generati = tok(domanda["testo"]) + tok(REGOLE_ROUTER) + tok_strumenti("router"), 0
    if legge_pagina:
        letti += tok(testi.indice) + tok(pagina.testo_completo)
    if legge_db:
        letti += tok(testi.ddl) + tok(_json(risultato))
        generati += tok(sql)
    return letti, generati

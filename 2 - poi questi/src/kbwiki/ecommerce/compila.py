"""Compilazione della wiki del reparto e-commerce a partire dallo stato del database.

Scrive lo schema, le pagine testuali di `testi`, le pagine con sezione dati di `pagine_dati`, le query
verificate, l'indice e il registro delle operazioni. Le tabelle delle pagine sono il risultato delle
query verificate; la prosa e' un testo fisso.
"""
import os

from .. import config as C
from .. import pagine, semantica
from . import pagine_dati, testi


def data_ultimo_caricamento(conn):
    return conn.execute("SELECT MAX(eseguito_il) FROM caricamenti").fetchone()[0]


def mercati(conn):
    return [r[0] for r in conn.execute("SELECT name FROM shopify_markets ORDER BY id")]


def calcola_vista(conn, misura, dal, al):
    """Esegue la query verificata di una misura: {(mese, colonna): valore}, con zero dove non ci sono righe."""
    d0 = semantica.intervallo("mese", dal)[0].isoformat()
    d1 = semantica.intervallo("mese", al)[1].isoformat()
    colonne = [semantica.ETICHETTA_TOTALE] if misura in pagine_dati.SENZA_MERCATO else mercati(conn)
    celle = {(m, c): 0 for m in semantica.mesi_tra(dal, al) for c in colonne}
    for mese, colonna, valore in conn.execute(pagine_dati.QUERY_VERIFICATE[misura], {"dal": d0, "al": d1}):
        celle[(mese, colonna)] = valore if valore is not None else 0
    return colonne, celle


def _indice(tc):
    righe = ["# Indice della wiki", "", "Aggiornato il %s." % tc, "", "## Pagine con dati di sintesi", ""]
    for nome, _titolo, _fonti, descrizione, _prosa, _contratto, _viste in pagine_dati.PAGINE:
        righe.append("- [[%s]] — %s" % (nome, descrizione))
    righe += ["", "## Regole, procedure e organizzazione", ""]
    for p in testi.PAGINE:
        righe.append("- [[%s]] — %s (pagina testuale)" % (p["nome"], p["indice"]))
    righe += ["", "## Convenzioni", "", "- [[schema]] — convenzioni della wiki e struttura del database", ""]
    return "\n".join(righe)


def _registro(tc):
    righe = ["# Registro delle operazioni", ""]
    for p in testi.PAGINE:
        righe += ["## [%s] ingest | %s" % (tc, ", ".join(p["fonti"])), "Scritta la pagina %s." % p["nome"], ""]
    righe += ["## [%s] compilazione | Viste del testo" % tc,
              "Ricalcolate con le query verificate le tabelle di tutte le pagine con dati di sintesi.", ""]
    return "\n".join(righe)


def compila(conn, cartella, tc=None, dal=None, al=None):
    """Scrive la wiki nella cartella e la restituisce come {nome: Pagina}."""
    tc = tc or data_ultimo_caricamento(conn)
    dal, al = dal or C.VISTE_DAL, al or C.VISTE_AL
    os.makedirs(os.path.join(cartella, "query"), exist_ok=True)
    for misura, sql in pagine_dati.QUERY_VERIFICATE.items():
        with open(os.path.join(cartella, "query", pagine_dati.file_query(misura)), "w", encoding="utf-8") as f:
            f.write(sql + "\n")
    pagine.scrivi(os.path.join(cartella, "schema.md"), pagine_dati.SCHEMA_FRONTMATTER, pagine_dati.SCHEMA)
    for p in testi.PAGINE:
        pagine.scrivi(os.path.join(cartella, p["nome"] + ".md"),
                      {"titolo": p["titolo"], "fonti": p["fonti"], "tipo": "pagina_testuale", "compilata_il": tc},
                      p["corpo"])
    mesi = semantica.mesi_tra(dal, al)
    for nome, titolo, fonti, _descrizione, prosa, contratto, viste in pagine_dati.PAGINE:
        c = contratto(tc)
        for v in c["viste_testo"]:
            v["periodo"] = {"dal": dal, "al": al}
        parti = [pagine.SEZIONE_DATI, "", "Valori calcolati sui dati registrati entro il %s." % tc, ""]
        for titolo_tabella, misura, formato in viste:
            colonne, celle = calcola_vista(conn, misura, dal, al)
            parti += ["### " + titolo_tabella, "", "<!-- vista: %s -->" % misura,
                      pagine.tabella_markdown(mesi, colonne, celle, formato), ""]
        pagine.scrivi(os.path.join(cartella, nome + ".md"),
                      {"titolo": titolo, "tipo": "pagina_con_dati", "compilata_il": tc, "fonti": fonti,
                       "contratto": c},
                      prosa + "\n" + "\n".join(parti))
    for nome, testo in (("index.md", _indice(tc)), ("log.md", _registro(tc))):
        with open(os.path.join(cartella, nome), "w", encoding="utf-8") as f:
            f.write(testo)
    return pagine.carica_wiki(cartella)

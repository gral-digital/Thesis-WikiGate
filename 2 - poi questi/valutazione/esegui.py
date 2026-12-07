"""Esegue la valutazione controllata e scrive i risultati nella cartella `risultati/`.

Uso, dalla radice del repository:

    python3 -m valutazione.esegui

Passi: genera gli eventi dal seme, costruisce il database allo stato della
compilazione e allo stato delle domande, compila le due varianti della wiki,
genera le domande, esegue le configurazioni e le ablazioni, esegue il lint.
"""
import csv
import json
import os
import sqlite3
import sys

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RADICE, "src"))

from kbwiki import compila_wiki, config as C, contratto, genera_dati, lint, semantica  # noqa: E402

from valutazione import configurazioni, costi, domande as mod_domande, verita  # noqa: E402


def prepara(radice=RADICE, seme=C.SEME):
    """Dati, wiki e domande del caso di studio. Restituisce un dizionario di oggetti e percorsi."""
    eventi = genera_dati.genera_eventi(seme)
    db_t0 = genera_dati.costruisci_db(os.path.join(radice, "dati", "stato_compilazione.sqlite"),
                                      eventi, C.DATA_COMPILAZIONE)
    db_t1 = genera_dati.costruisci_db(os.path.join(radice, "dati", "stato_domande.sqlite"),
                                      eventi, C.DATA_DOMANDE)
    contratto.scrivi_schema(os.path.join(radice, "schema", "contratto.schema.json"))
    conn = sqlite3.connect(db_t0)
    wiki = {v: compila_wiki.compila(conn, os.path.join(radice, "wiki", "v%d" % v), v) for v in (2, 1)}
    conn.close()
    return {"eventi": eventi, "db_t0": db_t0, "db_t1": db_t1, "wiki": wiki,
            "domande": mod_domande.genera(), "dati": verita.Dati(db_t1)}


def testi_per_costi(radice, db, colonne_extra=0):
    """Testi fissi del modello dei costi. `radice` e' la cartella che contiene `wiki/`; le skill sono nel repository."""
    def leggi(*parti):
        with open(os.path.join(*parti), encoding="utf-8") as f:
            return f.read()
    conn = sqlite3.connect(db)
    descrizioni = {}
    for t in configurazioni.tabelle_database(db):
        colonne = conn.execute("PRAGMA table_info(%s)" % t).fetchall()
        descrizioni[t] = "%s(%s)" % (t, ", ".join("%s %s" % (c[1], c[2]) for c in colonne))
    conn.close()
    query = {m: compila_wiki.QUERY_VERIFICATE[f] for m, f in compila_wiki.MISURA_DI_QUERY.items()}
    query["tasso_reso"] = query["numero_resi"] + "\n" + query["numero_ordini"]
    indice = costi.indice_esteso(leggi(radice, "wiki", "v2", "index.md"), colonne_extra)
    return costi.Testi(leggi(RADICE, "skill", "discesa-nei-dati", "SKILL.md"),
                       leggi(RADICE, "skill", "discesa-nei-dati-v1", "SKILL.md"),
                       costi.schema_ddl(colonne_extra), descrizioni, query, indice)


def scrivi_csv(percorso, righe, campi=None):
    campi = campi or list(righe[0].keys())
    with open(percorso, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campi, extrasaction="ignore")
        w.writeheader()
        w.writerows(righe)


def principale():
    ris = os.path.join(RADICE, "risultati")
    os.makedirs(ris, exist_ok=True)
    p = prepara()
    testi = testi_per_costi(RADICE, p["db_t1"])
    registro = os.path.join(ris, "decisioni_proposta.jsonl")
    if os.path.exists(registro):
        os.remove(registro)

    riepiloghi, dettaglio, per_categoria = {}, [], []
    nomi = configurazioni.PRINCIPALI + [a for a in configurazioni.ABLAZIONI if a != "proposta_v2"]
    for nome in nomi:
        righe, totali = configurazioni.esegui(
            nome, p["domande"], p["wiki"], p["db_t1"], p["dati"], C.DATA_DOMANDE, testi,
            registro=registro if nome == "proposta_v2" else None)
        r = configurazioni.riepilogo(righe)
        assert r["letture_registri"] == totali["metadati"]
        riepiloghi[nome] = r
        dettaglio += righe
        for cat in sorted(mod_domande.CATEGORIE):
            sotto = [x for x in righe if x["categoria"] == cat]
            rc = configurazioni.riepilogo(sotto)
            per_categoria.append(dict({"configurazione": nome, "categoria": cat}, **rc))

    # composizione dell'insieme di domande ed esiti corretti (pagine della versione 2 e della 1)
    composizione = []
    for cat, titolo in sorted(mod_domande.CATEGORIE.items()):
        riga = {"categoria": cat, "titolo": titolo,
                "n": sum(1 for d in p["domande"] if d["categoria"] == cat),
                "esempio": next(d["testo"] for d in p["domande"] if d["categoria"] == cat)}
        for v in (2, 1):
            esiti = {}
            for d in p["domande"]:
                if d["categoria"] == cat:
                    e = verita.esito_corretto(d, p["wiki"][v][d["richiesta"]["pagina"]], p["dati"],
                                              C.DATA_DOMANDE)["esito"]
                    esiti[e] = esiti.get(e, 0) + 1
            riga["esiti_v%d" % v] = esiti
        composizione.append(riga)

    rapporto_lint = lint.esegui(p["wiki"][2], os.path.join(RADICE, "wiki", "v2"), p["db_t1"], registro)
    conn = sqlite3.connect(p["db_t1"])
    fine_viste = semantica.intervallo("mese", C.VISTE_AL)[1].isoformat()
    istanza = {
        "seme": C.SEME, "compilazione": C.DATA_COMPILAZIONE.isoformat(), "domande_il": C.DATA_DOMANDE.isoformat(),
        "database": genera_dati.riepilogo(p["db_t1"]),
        "rettifiche_dopo_compilazione": conn.execute(
            "SELECT COUNT(*) FROM registro_modifiche WHERE registrato_il > ?",
            (C.DATA_COMPILAZIONE.isoformat(),)).fetchone()[0],
        "resi_registrati_dopo_compilazione": conn.execute(
            "SELECT COUNT(*) FROM resi WHERE registrato_il > ? AND data_reso <= ?",
            (C.DATA_COMPILAZIONE.isoformat(), C.DATA_COMPILAZIONE.isoformat())).fetchone()[0],
        # di queste registrazioni tardive, quelle che ricadono nei mesi coperti dalle viste
        "rettifiche_nei_mesi_coperti": conn.execute(
            "SELECT COUNT(*) FROM registro_modifiche JOIN ordini ON ordini.id = registro_modifiche.riga_id "
            "WHERE registro_modifiche.registrato_il > ? AND ordini.data_consegna <= ?",
            (C.DATA_COMPILAZIONE.isoformat(), fine_viste)).fetchone()[0],
        "resi_tardivi_nei_mesi_coperti": conn.execute(
            "SELECT COUNT(*) FROM resi WHERE registrato_il > ? AND data_reso <= ?",
            (C.DATA_COMPILAZIONE.isoformat(), fine_viste)).fetchone()[0],
        # eventi nuovi, cioe' avvenuti dopo la compilazione
        "ordini_dopo_compilazione": conn.execute(
            "SELECT COUNT(*) FROM ordini WHERE data_consegna > ?", (C.DATA_COMPILAZIONE.isoformat(),)).fetchone()[0],
        "resi_dopo_compilazione": conn.execute(
            "SELECT COUNT(*) FROM resi WHERE data_reso > ?", (C.DATA_COMPILAZIONE.isoformat(),)).fetchone()[0],
        "numero_domande": len(p["domande"]),
        "colonne_schema": costi.conta_colonne(testi.ddl),
        "token_schema": costi.tok(testi.ddl),
        "token_pagine": {v: {n: {"completa": costi.tok(pg.testo_completo),
                                 "frontmatter": costi.tok(pg.testo_frontmatter),
                                 "prosa": costi.tok(pg.prosa)}
                             for n, pg in p["wiki"][v].items() if pg.frontmatter}
                         for v in (2, 1)},
        "token_skill": {"v2": costi.tok(testi.skill_v2), "v1": costi.tok(testi.skill_v1)},
        "token_indice": costi.tok(testi.indice),
        "token_strumenti": {str(k): costi.tok_strumenti(k) for k in costi.STRUMENTI_DI},
        "domande_distinte": len({d["testo"] for d in p["domande"]}),
    }
    conn.close()

    with open(os.path.join(ris, "riepilogo.json"), "w", encoding="utf-8") as f:
        json.dump({"istanza": istanza, "configurazioni": riepiloghi, "composizione": composizione,
                   "lint": rapporto_lint}, f, ensure_ascii=False, indent=2)
    scrivi_csv(os.path.join(ris, "dettaglio.csv"), dettaglio)
    scrivi_csv(os.path.join(ris, "per_categoria.csv"), per_categoria)
    with open(os.path.join(ris, "domande.json"), "w", encoding="utf-8") as f:
        json.dump(p["domande"], f, ensure_ascii=False, indent=1)
    return riepiloghi, istanza, composizione, rapporto_lint


if __name__ == "__main__":
    riepiloghi, istanza, composizione, rapporto_lint = principale()
    print(json.dumps(istanza, ensure_ascii=False, indent=1))
    campi = ["decisioni_corrette", "risposte_corrette", "discese", "mancate_discese", "discese_superflue",
             "chiarimenti_mancati", "chiarimenti", "risposte_livello_1", "risposte_livello_2",
             "risposte_livello_3", "query_complete", "query_controllo", "letture_registri", "token_letti",
             "token_generati", "token_totali"]
    for nome, r in riepiloghi.items():
        print("%-38s" % nome, " ".join(
            "%s=%s" % (c[:14], ("%.3f" % r[c]) if isinstance(r[c], float) else r[c]) for c in campi))
    for riga in composizione:
        print(riga["categoria"], riga["n"], riga["esiti_v2"], riga["esiti_v1"], "|", riga["esempio"])
    print("lint:", json.dumps(rapporto_lint, ensure_ascii=False)[:1500])

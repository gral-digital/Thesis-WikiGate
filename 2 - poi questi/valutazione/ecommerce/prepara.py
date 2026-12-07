"""Prepara il caso di studio e-commerce: database, wiki, domande e valori veri.

Uso, dalla radice del repository:

    python3 -m valutazione.ecommerce.prepara

Simula dal seme la storia del negozio e del magazzino, costruisce il database allo stato della
compilazione e allo stato delle domande, compila la wiki, genera le domande e controlla che la procedura
della proposta, con l'interpretazione di riferimento, dia per ogni domanda il valore vero calcolato in
modo indipendente. Scrive `risultati/ecommerce/domande.json` e `risultati/ecommerce/controllo.json`.
"""
import collections
import json
import os
import shutil
import sqlite3
import sys

RADICE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(RADICE, "src"))
sys.path.insert(0, RADICE)

from kbwiki import config as C, esecutore_sql, lint, pagine, risolutore, strumenti  # noqa: E402
from kbwiki.ecommerce import compila, dati as mod_dati  # noqa: E402

from valutazione.ecommerce import domande as mod_domande, verita  # noqa: E402


def prepara(radice=RADICE, seme=C.SEME, ricostruisci=True):
    """Dati, wiki e domande del caso e-commerce. Restituisce un dizionario di oggetti e percorsi."""
    db_t0 = os.path.join(radice, "dati", "ecommerce_compilazione.sqlite")
    db_t1 = os.path.join(radice, "dati", "ecommerce_domande.sqlite")
    cartella = os.path.join(radice, "wiki", "ecommerce")
    if ricostruisci or not (os.path.exists(db_t0) and os.path.exists(db_t1) and os.path.isdir(cartella)):
        eventi = mod_dati.genera_eventi(seme)
        mod_dati.costruisci_db(db_t0, eventi, mod_dati.STATO_COMPILAZIONE)
        mod_dati.costruisci_db(db_t1, eventi, mod_dati.STATO_DOMANDE)
        if os.path.isdir(cartella):
            shutil.rmtree(cartella)
        conn = sqlite3.connect(db_t0)
        compila.compila(conn, cartella)
        conn.close()
    wiki, dati = pagine.carica_wiki(cartella), verita.Dati(db_t1)
    generate = mod_domande.genera()
    scartate = set(mod_domande.senza_valore(generate, dati))      # rapporti con il denominatore nullo nei dati
    domande = [d for d in generate if d["id"] not in scartate]
    domande += mod_domande.superate(domande, wiki, dati)          # i valori del testo superati dopo la compilazione
    return {"db_t0": db_t0, "db_t1": db_t1, "cartella_wiki": cartella, "wiki": wiki, "domande": domande,
            "dati": dati, "oggi": mod_dati.OGGI, "dati_al": mod_dati.STATO_DOMANDE, "scartate": sorted(scartate)}


# Criteri con cui lo strumento della proposta puo' decidere quando scendere nei dati: opzioni del risolutore.
# Il contratto e la query generata sono gli stessi; cambia soltanto la regola.
CRITERI = collections.OrderedDict([
    ("proposta", ("Registro delle modifiche, per dipendenza (proposta)", {})),
    ("per_riga", ("Registro delle modifiche, per riga", {"freschezza": "riga"})),
    ("per_eta", ("Età del periodo: dal testo soltanto i mesi consolidati", {"freschezza": "eta"})),
    ("sempre", ("Discesa sempre", {"risposta_dal_testo": False, "freschezza": None})),
    ("senza_freschezza", ("Nessun controllo: dal testo ogni volta che il valore c'è", {"freschezza": None})),
])


def criteri(p):
    """Confronto dei criteri di discesa a parita' di contratto e di interpretazione della domanda, senza modello.

    Per ogni criterio: risposte sbagliate, risposte prese dal testo e dal database, discese superflue (il testo
    bastava) e mancate (il testo era superato o non bastava), query eseguite sul database.
    """
    righe = []
    for nome, (etichetta, opzioni) in CRITERI.items():
        c = controllo(p, **opzioni)
        righe.append({"criterio": nome, "etichetta": etichetta, "risposte_errate": len(c["risposte_errate"]),
                      "mancate_discese": len(c["mancate_discese"]), "discese_superflue": len(c["discese_superflue"]),
                      "valori_dal_testo": c["livelli_di_affidabilita"].get("1", 0),
                      "valori_dal_database": c["livelli_di_affidabilita"].get("2", 0),
                      "query_di_calcolo": c["query"]["completa"], "query_di_controllo": c["query"]["controllo"]})
    return righe


def controllo(p, **opzioni):
    """Procedura della proposta con l'interpretazione di riferimento, confrontata con i valori veri. Con
    `opzioni` si cambia il criterio di discesa del risolutore."""
    es = esecutore_sql.Esecutore(p["db_t1"], strumenti.perimetro(p["wiki"]))
    ris = risolutore.Risolutore(p["wiki"], es, risolutore.Opzioni(**opzioni), oggi=p["oggi"])
    errate, superflue, mancate = [], [], []
    esiti, livelli = collections.Counter(), collections.Counter()
    for d in p["domande"]:
        r = d["richiesta"]
        atteso = verita.esito_corretto(d, p["wiki"][r["pagina"]], p["dati"], p["oggi"])
        esiti[atteso["esito"]] += 1
        if r["intento"] == "assente":      # nessuna fonte: la procedura non ha nulla da risolvere
            continue
        if r["intento"] == "classifica":      # un valore per ciascun candidato, poi il confronto
            spec, valori, fonti = r["specifica"], {}, set()
            for nome, sel in verita.candidati(spec).items():
                out = ris.risolvi({"intento": "dato", "pagina": r["pagina"], "misura": spec["misura"], "selezioni": sel})
                livelli[str(out.get("livello"))] += 1
                fonti.add(out["esito"])
                if out["valore"] is not None:
                    valori[nome] = out["valore"]
            estremo = (max if spec["verso"] == "massimo" else min)(valori.values())
            primi = [nome for nome, v in valori.items() if verita.coincide(v, estremo)]
            if not set(primi) <= set(atteso["pari"]):
                errate.append(d["id"])
            elif atteso["esito"] == "testo" and fonti != {"testo"}:
                superflue.append(d["id"])
            elif atteso["esito"] != "testo" and fonti == {"testo"}:
                mancate.append(d["id"])
            continue
        out = ris.risolvi(r)
        livelli[str(out.get("livello"))] += 1
        if r["intento"] == "concetto":
            giusta = out["esito"] == "testo"
        elif atteso["esito"] == "chiarimento":
            giusta = out["esito"] == "chiarimento" or (
                bool(out["assunzioni"]) and verita.coincide(out["valore"], atteso.get("vero_predefinito")))
        elif r["intento"] == "fuori_classe":
            giusta = verita.coincide(out["valore"][0][0] if out["valore"] else None, atteso["vero"])
        else:
            giusta = verita.coincide(out["valore"], atteso["vero"])
            if giusta and atteso["esito"] == "testo" and out["esito"] != "testo":
                superflue.append(d["id"])
            if atteso["esito"] != "testo" and out["esito"] == "testo":
                mancate.append(d["id"])
        if not giusta:
            errate.append(d["id"])
    return {"domande": len(p["domande"]), "risposte_errate": errate, "discese_superflue": superflue,
            "mancate_discese": mancate, "esiti_corretti": dict(esiti), "livelli_di_affidabilita": dict(livelli),
            "query": dict(es.contatori)}


def principale():
    p = prepara()
    uscita = os.path.join(RADICE, "risultati", "ecommerce")
    os.makedirs(uscita, exist_ok=True)
    with open(os.path.join(uscita, "domande.json"), "w", encoding="utf-8") as f:
        json.dump(p["domande"], f, ensure_ascii=False, indent=1)
    riepilogo = {
        "seme": C.SEME, "stato_alla_compilazione": mod_dati.STATO_COMPILAZIONE.isoformat(),
        "stato_alle_domande": mod_dati.STATO_DOMANDE.isoformat(), "giorno_delle_domande": mod_dati.OGGI.isoformat(),
        "database": mod_dati.riepilogo(p["db_t1"]),
        "wiki": {"pagine_testuali": sum(1 for x in p["wiki"].values() if x.frontmatter.get("tipo") == "pagina_testuale"),
                 "pagine_con_dati": sum(1 for x in p["wiki"].values() if x.ha_dati),
                 "viste": sum(len(x.viste) for x in p["wiki"].values()),
                 "valori_riportati": sum(len(v) for x in p["wiki"].values() for v in x.viste.values())},
        "domande_per_categoria": dict(sorted(collections.Counter(d["categoria"] for d in p["domande"]).items())),
        "domande_scartate_per_denominatore_nullo": p["scartate"],
        "controllo": controllo(p),
        "criteri_di_discesa": criteri(p),
    }
    r = lint.esegui(p["wiki"], p["cartella_wiki"], p["db_t1"])
    riepilogo["lint"] = {k: (len(v) if isinstance(v, list) else v) for k, v in r.items() if k != "registro_decisioni"}
    with open(os.path.join(uscita, "controllo.json"), "w", encoding="utf-8") as f:
        json.dump(riepilogo, f, ensure_ascii=False, indent=1)
    c = riepilogo["controllo"]
    print("Database: %d tabelle, %d colonne" % (riepilogo["database"]["tabelle"], riepilogo["database"]["colonne"]))
    print("Wiki: %(pagine_testuali)d pagine testuali, %(pagine_con_dati)d con dati, %(valori_riportati)d valori riportati"
          % riepilogo["wiki"])
    print("Domande: %d in %d categorie%s" % (c["domande"], len(riepilogo["domande_per_categoria"]),
                                             "; scartate %d" % len(p["scartate"]) if p["scartate"] else ""))
    print("Controllo con l'interpretazione di riferimento: %d risposte errate, %d discese superflue, %d mancate discese"
          % (len(c["risposte_errate"]), len(c["discese_superflue"]), len(c["mancate_discese"])))
    print("Criteri di discesa a parità di contratto, senza modello:")
    print("  %-58s %7s %9s %9s %10s %9s %9s" % ("criterio", "errate", "dal testo", "dal db", "superflue", "calcolo", "controllo"))
    for x in riepilogo["criteri_di_discesa"]:
        print("  %-58s %7d %9d %9d %10d %9d %9d" % (x["etichetta"], x["risposte_errate"], x["valori_dal_testo"],
                                                    x["valori_dal_database"], x["discese_superflue"],
                                                    x["query_di_calcolo"], x["query_di_controllo"]))
    return 1 if c["risposte_errate"] else 0


if __name__ == "__main__":
    sys.exit(principale())

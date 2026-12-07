"""Operazione di lint per le pagine con sezione dati.

Controlli:
1. struttura dei contratti (schema JSON e coerenza con lo schema della wiki);
2. riferimenti: esistenza nel catalogo del database delle tabelle e delle
   colonne citate (tabelle, registro delle modifiche, registro dei caricamenti,
   colonne del tempo e delle dipendenze) ed esistenza dei file delle query;
3. copertura: tabelle del database fuori dal perimetro, che l'agente, entrando
   dalla wiki, non raggiungerebbe mai, e viste che iniziano prima della
   copertura dichiarata dei dati;
4. ricalcolo delle viste del testo, in due modi: con la query verificata
   indicata da ciascuna vista e con la query generata dalla definizione della
   misura. Se i due risultati differiscono, la definizione e la query
   verificata non descrivono la stessa misura e il contratto va corretto; le
   celle che non coincidono piu' con il testo vanno ricompilate, e per ciascuna
   si riporta l'eta' del mese al momento della compilazione;
5. finestra di consolidamento: una cella cambiata benche' dichiarata
   consolidata indica che la finestra e' troppo corta;
6. registro delle decisioni: conteggio di esiti, motivi e livelli di
   affidabilita', ed elenco delle richieste arrivate al terzo livello (query
   scritte dal modello), raggruppate per forma della query: sono le candidate a
   diventare misure del contratto o query verificate.
"""
import json
import os
import re
import sqlite3
from collections import Counter
from datetime import date

from . import contratto, freschezza, semantica, strumenti


def _forma(sql):
    """Forma di una query: il testo con i valori sostituiti da segnaposto."""
    sql = re.sub(r"'(?:[^']|'')*'", "?", sql)
    sql = re.sub(r"\b\d+(?:\.\d+)?\b", "?", sql)
    return " ".join(sql.split())


def _colonna_esiste(catalogo, colonna):
    tab, _, nome = colonna.partition(".")
    return tab in catalogo and nome in catalogo[tab]


def esegui(pagine, cartella_wiki, percorso_db, registro_decisioni=None):
    conn = sqlite3.connect("file:%s?mode=ro" % percorso_db, uri=True)
    catalogo = {t: {r[1] for r in conn.execute("PRAGMA table_info(%s)" % t)}
                for (t,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    schema = semantica.Schema(pagine["schema"].frontmatter)
    rapporto = {"errori_contratto": [], "riferimenti_mancanti": [], "tabelle_non_coperte": [],
                "viste_fuori_copertura": [], "definizioni_discordanti": [], "celle_da_ricompilare": [],
                "violazioni_consolidamento": [], "viste_verificate": 0, "celle_verificate": 0}

    def manca(pagina, riferimento):
        rapporto["riferimenti_mancanti"].append({"pagina": pagina, "riferimento": riferimento})

    if schema.caricamenti and schema.caricamenti["tabella"] not in catalogo:
        manca("schema", schema.caricamenti["tabella"])
    for colonna in schema.livelli.values():
        if not _colonna_esiste(catalogo, colonna):
            manca("schema", colonna)
    for nome, pagina in sorted(pagine.items()):
        if not pagina.ha_dati:
            continue
        try:
            c = contratto.normalizza(pagina.frontmatter, schema)
        except contratto.ContrattoNonValido as e:
            rapporto["errori_contratto"].append({"pagina": nome, "errore": str(e)})
            continue
        # 2. riferimenti
        for tab, d in c["tabelle"].items():
            if tab not in catalogo:
                manca(nome, tab)
            for col in (d["tempo"], d["inserimento"], d["modifica"]):
                if col and not _colonna_esiste(catalogo, col):
                    manca(nome, col)
        if c["registro_modifiche"] and c["registro_modifiche"] not in catalogo:
            manca(nome, c["registro_modifiche"])
        for m in c["misure_sql"].values():
            if m["tipo"] == "rapporto":
                continue
            for col in [m["tempo"]] + m.get("dipende_da", []):
                if not _colonna_esiste(catalogo, col):
                    manca(nome, col)
        file_query = set(c["query_verificate"]) | {v["query"] for v in c["viste"] if v["query"]}
        for f in sorted(file_query):
            if not os.path.exists(os.path.join(cartella_wiki, "query", f)):
                manca(nome, "query/" + f)
        # 3-5. viste
        for vista in c["viste"]:
            if c["copertura_dal"] and vista["dal"] < c["copertura_dal"][:7]:
                rapporto["viste_fuori_copertura"].append({"pagina": nome, "misura": vista["misura"]})
            percorso = os.path.join(cartella_wiki, "query", vista["query"] or "")
            if not vista["query"] or not os.path.exists(percorso):
                continue
            with open(percorso, encoding="utf-8") as f:
                sql = f.read()
            d0 = semantica.intervallo("mese", vista["dal"])[0].isoformat()
            d1 = semantica.intervallo("mese", vista["al"])[1].isoformat()
            attuali = {k: 0 for k in pagina.viste.get(vista["misura"], {})}
            for mese, luogo, valore in conn.execute(sql, {"dal": d0, "al": d1}):
                attuali[(mese, luogo)] = valore
            rapporto["viste_verificate"] += 1
            # la query verificata e la definizione della misura devono dare lo stesso risultato
            try:
                generata, par = semantica.sql_misura_raggruppata(
                    schema, c["misure_sql"], vista["misura"], vista["livelli"]["luogo"], d0, d1)
                dalla_definizione = {(mese, luogo): valore for mese, luogo, valore in conn.execute(generata, par)}
            except (sqlite3.Error, KeyError, ValueError) as e:
                manca(nome, "definizione di %s: %s" % (vista["misura"], e))
            else:
                diverse = [k for k in sorted(set(attuali) | set(dalla_definizione))
                           if abs((attuali.get(k) or 0) - (dalla_definizione.get(k) or 0)) > 0.004]
                if diverse:
                    k = diverse[0]
                    rapporto["definizioni_discordanti"].append({
                        "pagina": nome, "misura": vista["misura"], "celle": len(diverse),
                        "esempio": {"mese": k[0], "luogo": k[1], "query_verificata": attuali.get(k),
                                    "definizione": dalla_definizione.get(k)}})
            compilata = date.fromisoformat(vista["compilata_il"])
            for cella, valore in sorted(attuali.items()):
                rapporto["celle_verificate"] += 1
                nel_testo = pagina.viste.get(vista["misura"], {}).get(cella)
                if nel_testo is None or abs(nel_testo - valore) > 0.004:
                    voce = {"pagina": nome, "misura": vista["misura"], "mese": cella[0], "luogo": cella[1],
                            "nel_testo": nel_testo, "attuale": valore,
                            "eta_giorni": (compilata - semantica.intervallo("mese", cella[0])[1]).days}
                    rapporto["celle_da_ricompilare"].append(voce)
                    if freschezza.consolidata(cella[0], vista["compilata_il"], c["consolidamento_giorni"]):
                        rapporto["violazioni_consolidamento"].append(voce)
    rapporto["tabelle_non_coperte"] = sorted(set(catalogo) - strumenti.perimetro(pagine))
    conn.close()
    if registro_decisioni and os.path.exists(registro_decisioni):
        esiti, motivi, livelli, forme = Counter(), Counter(), Counter(), Counter()
        with open(registro_decisioni, encoding="utf-8") as f:
            for riga in f:
                voce = json.loads(riga)
                e, r = voce["esito"], voce["richiesta"]
                esiti[e["esito"]] += 1
                motivi[e["motivo"]] += 1
                livelli[str(e["livello"])] += 1
                if e["livello"] == 3:
                    forme[_forma(r.get("sql") or r.get("sql_libero") or "")] += 1
        rapporto["registro_decisioni"] = {
            "esiti": dict(esiti), "motivi": dict(motivi), "livelli": dict(livelli),
            "terzo_livello": [{"forma": f, "richieste": n} for f, n in forme.most_common()]}
    return rapporto

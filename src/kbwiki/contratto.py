"""Contratto di discesa: schema, convalida e forma normalizzata.

Il contratto e' la sezione del frontmatter che descrive le tabelle collegate
alla pagina, le misure, le viste del testo e i parametri richiesti. Questo
modulo ne verifica la struttura con uno JSON Schema (convalidato da un
validatore minimo, senza dipendenze) e i vincoli che uno schema non esprime, e
ne produce una forma normalizzata usata dal risolutore.

Sono gestite due versioni: la 2 e' quella proposta nella tesi; la 1 riproduce il
contratto della prima stesura (sommabilita' booleana, rapporti memorizzati con
valori arrotondati, una sola colonna di modifica per tabella) e serve soltanto
al confronto sperimentale.
"""
import json
import os
import re


PERCORSO_SCHEMA = os.path.join(os.path.dirname(__file__), "..", "..", "schema", "contratto.schema.json")

_MESE = r"^\d{4}-(0[1-9]|1[0-2])$"
_GIORNO = r"^\d{4}-\d{2}-\d{2}$"
_COLONNA = r"^[a-z_]+\.[a-z_]+$"

SCHEMA_V2 = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "Contratto di discesa (versione 2)",
    "type": "object",
    "required": ["versione", "tabelle", "grana", "copertura", "misure", "viste_testo"],
    "additionalProperties": False,
    "properties": {
        "versione": {"enum": [2]},
        "tabelle": {
            "type": "object",
            "additionalProperties": {
                "type": "object",
                "required": ["tempo"],
                "additionalProperties": False,
                "properties": {
                    "tempo": {"type": "string", "pattern": _COLONNA},
                    "inserimento": {"type": "string", "pattern": _COLONNA},
                    "modifica": {"type": "string", "pattern": _COLONNA},
                },
            },
        },
        "registro_modifiche": {"type": "string"},
        "grana": {
            "type": "object",
            "required": ["tempo", "luogo", "prodotto"],
            "additionalProperties": False,
            "properties": {"tempo": {"type": "string"}, "luogo": {"type": "string"},
                           "prodotto": {"type": "string"}},
        },
        "copertura": {
            "type": "object",
            "required": ["dal", "aggiornamento"],
            "additionalProperties": False,
            "properties": {
                "dal": {"type": "string", "pattern": _GIORNO},
                "aggiornamento": {"enum": ["giornaliero", "settimanale", "mensile", "continuo"]},
            },
        },
        "consolidamento_giorni": {"type": "integer", "minimum": 0},
        "misure": {
            "type": "object",
            "additionalProperties": {
                "type": "object",
                "required": ["tipo"],
                "additionalProperties": False,
                "properties": {
                    "tipo": {"enum": ["flusso", "stock", "rapporto"]},
                    "tabella": {"type": "string"},
                    "espressione": {"type": "string"},
                    "tempo": {"type": "string", "pattern": _COLONNA},
                    "dipende_da": {"type": "array", "items": {"type": "string", "pattern": _COLONNA}},
                    "numeratore": {"type": "string"},
                    "denominatore": {"type": "string"},
                    "descrizione": {"type": "string"},
                },
            },
        },
        "parametri_richiesti": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["nome"],
                "additionalProperties": False,
                "properties": {
                    "nome": {"type": "string"},
                    "predefinito": {"type": "string"},
                },
            },
        },
        "viste_testo": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["misura", "livelli", "periodo", "compilata_il", "query"],
                "additionalProperties": False,
                "properties": {
                    "misura": {"type": "string"},
                    "livelli": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {"tempo": {"type": "string"}, "luogo": {"type": "string"},
                                       "prodotto": {"type": "string"}},
                    },
                    "periodo": {
                        "type": "object",
                        "required": ["dal", "al"],
                        "additionalProperties": False,
                        "properties": {"dal": {"type": "string", "pattern": _MESE},
                                       "al": {"type": "string", "pattern": _MESE}},
                    },
                    "compilata_il": {"type": "string", "pattern": _GIORNO},
                    "query": {"type": "string"},
                },
            },
        },
        "usare_quando": {"type": "array", "items": {"type": "string"}},
        "non_usare_quando": {"type": "array", "items": {"type": "string"}},
        "query_verificate": {"type": "array", "items": {"type": "string"}},
    },
}


class ContrattoNonValido(ValueError):
    pass


# ------------------------------------------------- validatore JSON Schema minimo

_TIPI = {"object": dict, "array": list, "string": str, "integer": int, "number": (int, float),
         "boolean": bool}


def _convalida(valore, schema, percorso, errori):
    if "enum" in schema and valore not in schema["enum"]:
        errori.append("%s: valore %r non ammesso (ammessi: %s)" % (percorso, valore, schema["enum"]))
        return
    tipo = schema.get("type")
    if tipo:
        atteso = _TIPI[tipo]
        if not isinstance(valore, atteso) or (tipo in ("integer", "number") and isinstance(valore, bool)):
            errori.append("%s: atteso %s" % (percorso, tipo))
            return
    if isinstance(valore, str) and "pattern" in schema and not re.search(schema["pattern"], valore):
        errori.append("%s: %r non rispetta il formato %s" % (percorso, valore, schema["pattern"]))
    if isinstance(valore, (int, float)) and "minimum" in schema and valore < schema["minimum"]:
        errori.append("%s: minore del minimo %s" % (percorso, schema["minimum"]))
    if isinstance(valore, dict):
        for k in schema.get("required", []):
            if k not in valore:
                errori.append("%s: manca il campo obbligatorio '%s'" % (percorso, k))
        proprieta = schema.get("properties", {})
        aggiuntive = schema.get("additionalProperties", True)
        for k, v in valore.items():
            if k in proprieta:
                _convalida(v, proprieta[k], "%s.%s" % (percorso, k), errori)
            elif aggiuntive is False:
                errori.append("%s: campo non previsto '%s'" % (percorso, k))
            elif isinstance(aggiuntive, dict):
                _convalida(v, aggiuntive, "%s.%s" % (percorso, k), errori)
    if isinstance(valore, list):
        if "minItems" in schema and len(valore) < schema["minItems"]:
            errori.append("%s: servono almeno %d elementi" % (percorso, schema["minItems"]))
        if "items" in schema:
            for i, v in enumerate(valore):
                _convalida(v, schema["items"], "%s[%d]" % (percorso, i), errori)


def convalida(contratto, schema):
    """Solleva ContrattoNonValido con l'elenco degli errori di struttura e di coerenza.

    `schema` e' lo schema della wiki (semantica.Schema): le gerarchie dei livelli sono dichiarate li'.
    """
    errori = []
    _convalida(contratto, SCHEMA_V2, "contratto", errori)
    if not errori:
        errori += _coerenza(contratto, schema)
    if errori:
        raise ContrattoNonValido("; ".join(errori))


def _coerenza(c, schema):
    """Vincoli che lo schema JSON non esprime."""
    errori = []
    for dim, liv in c["grana"].items():
        if liv not in schema.gerarchie[dim]:
            errori.append("grana: livello '%s' non previsto per %s" % (liv, dim))
    if errori:
        return errori
    misure, tabelle = c["misure"], c["tabelle"]
    for nome, m in misure.items():
        if m["tipo"] == "rapporto":
            for parte in ("numeratore", "denominatore"):
                rif = m.get(parte)
                if rif not in misure:
                    errori.append("misura %s: %s '%s' non dichiarato" % (nome, parte, rif))
                elif misure[rif]["tipo"] != "flusso":
                    errori.append("misura %s: %s deve essere un flusso" % (nome, parte))
        else:
            for campo in ("tabella", "espressione", "tempo", "dipende_da"):
                if campo not in m:
                    errori.append("misura %s: manca '%s'" % (nome, campo))
            if m.get("tabella") not in tabelle:
                errori.append("misura %s: tabella '%s' non dichiarata" % (nome, m.get("tabella")))
                continue
            # una misura puo' dipendere dalle tabelle del contratto e dalle tabelle delle
            # dimensioni che la tabella dei fatti raggiunge attraverso le relazioni dichiarate
            ammesse = set(tabelle) | schema.collegate({m["tabella"]})
            for col in m.get("dipende_da", []):
                if col.split(".")[0] not in ammesse:
                    errori.append("misura %s: dipendenza '%s' fuori dalle tabelle dichiarate e collegate"
                                  % (nome, col))
    for i, v in enumerate(c["viste_testo"]):
        if v["misura"] not in misure:
            errori.append("vista %d: misura '%s' non dichiarata" % (i, v["misura"]))
        elif misure[v["misura"]]["tipo"] == "rapporto":
            errori.append("vista %d: un rapporto non si memorizza, si ricava dai componenti" % i)
        if v["periodo"]["dal"] > v["periodo"]["al"]:
            errori.append("vista %d: periodo non valido" % i)
        for dim, liv in v["livelli"].items():
            if liv not in schema.gerarchie[dim]:
                errori.append("vista %d: livello '%s' non previsto per %s" % (i, liv, dim))
            elif schema.piu_fine(dim, liv, c["grana"][dim]):
                errori.append("vista %d: livello %s piu' fine della grana dei dati" % (i, liv))
    dimensioni = [d for d in schema.gerarchie if d != "tempo"]
    for p in c.get("parametri_richiesti", []):
        if p["nome"] == "periodo":
            ammesso = "ultimo_mese_chiuso"
        elif p["nome"] in dimensioni:
            ammesso = schema.massimo[p["nome"]]  # l'intero: nazione per il luogo, tutti per il prodotto
        else:
            errori.append("parametro '%s' non previsto (ammessi: periodo, %s)" % (p["nome"], ", ".join(dimensioni)))
            continue
        if p.get("predefinito") not in (None, ammesso):
            errori.append("parametro %s: valore predefinito '%s' non ammesso (ammesso: %s)"
                          % (p["nome"], p["predefinito"], ammesso))
    return errori


def scrivi_schema(percorso=PERCORSO_SCHEMA):
    os.makedirs(os.path.dirname(percorso), exist_ok=True)
    with open(percorso, "w", encoding="utf-8") as f:
        json.dump(SCHEMA_V2, f, ensure_ascii=False, indent=2)
        f.write("\n")


# ---------------------------------------------------------- forma normalizzata

# Definizioni delle misure del caso di studio, usate per interpretare il contratto
# della versione 1, che descrive le misure soltanto a parole.
MISURE_CASO_DI_STUDIO = {
    "numero_resi": {"tipo": "flusso", "tabella": "resi", "espressione": "COUNT(*)",
                    "tempo": "resi.data_reso",
                    "dipende_da": ["resi.data_reso", "resi.ordine_id", "ordini.punto_vendita_id",
                                   "punti_vendita.area_id"]},
    "numero_ordini": {"tipo": "flusso", "tabella": "ordini", "espressione": "COUNT(*)",
                      "tempo": "ordini.data_consegna",
                      "dipende_da": ["ordini.data_consegna", "ordini.punto_vendita_id",
                                     "punti_vendita.area_id"]},
    "fatturato": {"tipo": "flusso", "tabella": "ordini", "espressione": "ROUND(SUM(ordini.importo), 2)",
                  "tempo": "ordini.data_consegna",
                  "dipende_da": ["ordini.importo", "ordini.data_consegna", "ordini.punto_vendita_id",
                                 "punti_vendita.area_id"]},
    "tasso_reso": {"tipo": "rapporto", "numeratore": "numero_resi", "denominatore": "numero_ordini"},
}

_TEMPO_TABELLA = {"resi": "resi.data_reso", "ordini": "ordini.data_consegna"}


def normalizza(frontmatter, schema):
    """Forma interna del contratto, uguale per le due versioni."""
    if "contratto" in frontmatter:  # versione 2
        c = frontmatter["contratto"]
        convalida(c, schema)
        return {
            "versione": 2,
            "grana": c["grana"],
            "aggiornamento": c["copertura"]["aggiornamento"],
            "copertura_dal": c["copertura"]["dal"],
            "tabelle": {t: {"tempo": d["tempo"], "inserimento": d.get("inserimento"),
                            "modifica": d.get("modifica")} for t, d in c["tabelle"].items()},
            "registro_modifiche": c.get("registro_modifiche"),
            "consolidamento_giorni": c.get("consolidamento_giorni"),
            "misure": c["misure"],
            "misure_sql": c["misure"],
            "parametri": [{"nome": p["nome"], "predefinito": p.get("predefinito")}
                          for p in c.get("parametri_richiesti", [])],
            "viste": [{"misura": v["misura"], "livelli": schema.completa_livelli(v["livelli"]),
                       "dal": v["periodo"]["dal"], "al": v["periodo"]["al"],
                       "compilata_il": v["compilata_il"], "query": v["query"],
                       "unita": None, "decimali": None}
                      for v in c["viste_testo"]],
            "query_verificate": c.get("query_verificate", []),
        }
    # versione 1 (prima stesura)
    d = frontmatter["dati"]
    misure = {}
    for nome, m in d["misure"].items():
        if m["sommabile"]:
            misure[nome] = dict(MISURE_CASO_DI_STUDIO[nome])
        else:
            # misura non sommabile memorizzata nel testo: leggibile soltanto al livello a cui e' scritta
            misure[nome] = {"tipo": "rapporto", "numeratore": None, "denominatore": None}
    colonne = {c.split(".")[0]: c for c in d["colonna_modifica"]}
    viste = []
    for v in frontmatter["viste_testo"]:
        dal, al = [x.strip() for x in v["periodo"].split("/")]
        viste.append({"misura": v["misura"], "livelli": schema.completa_livelli(v["livelli"]),
                      "dal": dal, "al": al, "compilata_il": frontmatter["compilata_il"], "query": None,
                      "unita": v.get("unita"), "decimali": v.get("decimali")})
    return {
        "versione": 1,
        "grana": d["grana"],
        "aggiornamento": None,
        "copertura_dal": None,
        "query_verificate": d.get("query_verificate", []),
        "tabelle": {t: {"tempo": _TEMPO_TABELLA[t], "inserimento": None, "modifica": colonne.get(t)}
                    for t in d["tabelle"]},
        "registro_modifiche": None,
        "consolidamento_giorni": None,
        "misure": misure,
        "misure_sql": MISURE_CASO_DI_STUDIO,
        "parametri": [{"nome": p, "predefinito": None} for p in d.get("parametri_richiesti", [])],
        "viste": viste,
    }


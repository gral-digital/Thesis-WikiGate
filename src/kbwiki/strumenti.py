"""Strumenti offerti all'agente: `leggi_pagina`, `risolvi`, `esegui_query`, `descrivi_tabella`.

Sono un involucro sottile del risolutore e dell'esecutore, con uno schema degli
argomenti dichiarato e indipendente dal protocollo con cui vengono esposti.
`server_mcp.py` li pubblica come strumenti MCP.

Il perimetro dei dati accessibili e' fatto dalle tabelle dichiarate nei
contratti, dalle tabelle che esse raggiungono attraverso le relazioni dichiarate
nello schema della wiki, dal registro delle modifiche e dal registro dei
caricamenti.

Chi chiama gli strumenti e' un modello linguistico, che puo' scrivere un nome in
modo diverso da come e' registrato. `risolvi` convalida percio' la richiesta
prima di eseguirla: un periodo scritto in una forma non prevista, un periodo
che comincia dopo la data dei dati, un luogo o un prodotto che non esistono
danno un errore che dice come correggere, e non un valore pari a zero.
"""
import re
from datetime import date

from . import contratto, esecutore_sql, pagine, risolutore, semantica

# forma del periodo per ciascun livello del tempo: espressione regolare e descrizione per i messaggi
FORMA_DEL_TEMPO = {"giorno": (r"\d{4}-\d{2}-\d{2}", "AAAA-MM-GG"), "mese": (r"\d{4}-(0[1-9]|1[0-2])", "AAAA-MM"),
                   "trimestre": (r"\d{4}-T[1-4]", "AAAA-Tn"), "anno": (r"\d{4}", "AAAA")}


MAX_MEMBRI = 150      # oltre questo numero i nomi di un livello non vengono elencati per intero


def _piatto(nome):
    """Forma di confronto di un nome: minuscole, con uno spazio al posto di trattini e spazi ripetuti."""
    return re.sub(r"[\s\-_]+", " ", str(nome).strip().lower())

# Le descrizioni entrano nella stima dei token del caso di base (valutazione/costi.py): cambiarle cambia i
# valori della Tabella 8.2 della tesi.
SCHEMI = {
    "leggi_pagina": {
        "descrizione": ("Legge una pagina della wiki. Con parte = frontmatter restituisce il solo contratto; con "
                        "parte = prosa il testo senza le tabelle dei dati di sintesi; con parte = completa tutto."),
        "argomenti": {
            "type": "object",
            "additionalProperties": False,
            "required": ["pagina"],
            "properties": {"pagina": {"type": "string"},
                           "parte": {"type": "string", "enum": ["frontmatter", "prosa", "completa"]}},
        },
    },
    "risolvi": {
        "descrizione": ("Risponde alla richiesta del valore di una misura dichiarata nel contratto di una pagina. "
                        "Stabilisce se il valore si ricava dal testo o va letto dal database e restituisce "
                        "esito, valore, fonte, data di aggiornamento e assunzioni."),
        "argomenti": {
            "type": "object",
            "additionalProperties": False,
            "required": ["pagina", "misura"],
            "properties": {
                "pagina": {"type": "string", "description": "Nome della pagina, senza estensione"},
                "misura": {"type": "string", "description": "Nome di una misura del contratto"},
                "tempo": {"type": "object", "description": "livello e valore: giorno AAAA-MM-GG, mese AAAA-MM, "
                                                           "trimestre AAAA-Tn, anno AAAA; omettere se la domanda "
                                                           "non indica il periodo"},
                "luogo": {"type": "object", "description": "livello e valore, cioe' il nome scritto come nelle "
                                                           "tabelle della pagina; omettere se non indicato"},
                "prodotto": {"type": "object", "description": "livello e valore; omettere se non indicato"},
            },
        },
    },
    "esegui_query": {
        "descrizione": ("Esegue una sola istruzione SELECT in sola lettura sulle tabelle del perimetro. "
                        "Da usare per elenchi, classifiche e filtri che `risolvi` non copre."),
        "argomenti": {"type": "object", "additionalProperties": False, "required": ["sql"],
                      "properties": {"sql": {"type": "string"}}},
    },
    "descrivi_tabella": {
        "descrizione": "Colonne e tipi di una tabella del perimetro, dal catalogo del database.",
        "argomenti": {"type": "object", "additionalProperties": False, "required": ["tabella"],
                      "properties": {"tabella": {"type": "string"}}},
    },
}


def perimetro(pagine_wiki):
    """Tabelle che l'agente puo' leggere, ricavate dai contratti e dallo schema della wiki."""
    schema = semantica.Schema(pagine_wiki["schema"].frontmatter)
    tabelle = set()
    for p in pagine_wiki.values():
        if p.ha_dati:
            try:
                c = contratto.normalizza(p.frontmatter, schema)
            except contratto.ContrattoNonValido:
                continue  # un contratto non valido non apre l'accesso ad alcuna tabella
            tabelle |= set(c["tabelle"])
            if c["registro_modifiche"]:
                tabelle.add(c["registro_modifiche"])
    tabelle |= schema.collegate(tabelle)
    if schema.caricamenti:
        tabelle.add(schema.caricamenti["tabella"])
    return tabelle


class Strumenti:
    def __init__(self, cartella_wiki, percorso_db, oggi=None, registro=None, opzioni=None):
        self.pagine = pagine.carica_wiki(cartella_wiki)
        self.esecutore = esecutore_sql.Esecutore(percorso_db, perimetro(self.pagine))
        self.risolutore = risolutore.Risolutore(self.pagine, self.esecutore, opzioni, oggi=oggi or date.today(),
                                                registro=registro)
        self._membri = {}

    def membri(self, livello):
        """Nomi che esistono per un livello del luogo o del prodotto, letti una volta dal database.

        Restituisce (nomi, tutti): se i nomi sono piu' di `MAX_MEMBRI` ne riporta soltanto i primi, e `tutti`
        e' falso.
        """
        if livello not in self._membri:
            tabella, colonna = self.risolutore.schema.livelli[livello].split(".")
            righe = self.esecutore.esegui("SELECT DISTINCT %s FROM %s ORDER BY 1 LIMIT %d"
                                          % (colonna, tabella, MAX_MEMBRI + 1), tipo="metadati")
            self._membri[livello] = ([r[0] for r in righe[:MAX_MEMBRI]], len(righe) <= MAX_MEMBRI)
        return self._membri[livello]

    def _tempo_valido(self, tempo):
        """Il periodo nella forma canonica, oppure un errore."""
        modello, forma = FORMA_DEL_TEMPO[tempo["livello"]]
        valore = str(tempo.get("valore") or "").strip().upper().replace("Q", "T")
        try:
            if not re.fullmatch(modello, valore):
                raise ValueError(valore)
            inizio, _fine = semantica.intervallo(tempo["livello"], valore)
        except ValueError:
            return None, {"errore": "periodo non valido per il livello %s: scrivere %s" % (tempo["livello"], forma)}
        if inizio > self.risolutore.oggi:
            return None, {"errore": "il periodo richiesto comincia dopo la data a cui sono aggiornati i dati (%s)"
                                    % self.risolutore.oggi.isoformat()}
        return {"livello": tempo["livello"], "valore": valore}, None

    def _nome_valido(self, dimensione, selezione):
        """La selezione con il nome scritto come nel database, oppure un errore con i nomi ammessi."""
        livello = selezione["livello"]
        if livello not in self.risolutore.schema.livelli:      # livello massimo: nessun nome da riconoscere
            return selezione, None
        ammessi, tutti = self.membri(livello)
        nome = {_piatto(m): m for m in ammessi}.get(_piatto(selezione["valore"]))
        if nome is None and not tutti:      # livello con molti valori: si cerca il nome scritto esattamente
            tabella, colonna = self.risolutore.schema.livelli[livello].split(".")
            righe = self.esecutore.esegui("SELECT %s FROM %s WHERE %s = ? LIMIT 1" % (colonna, tabella, colonna),
                                          (selezione["valore"],), tipo="metadati")
            nome = righe[0][0] if righe else None
        if nome is None:
            return None, {"errore": "%s non riconosciuto al livello %s: «%s». %s: %s"
                                    % (dimensione, livello, selezione["valore"],
                                       "Valori ammessi" if tutti else "Alcuni dei valori ammessi",
                                       ", ".join(map(str, ammessi if tutti else ammessi[:30])))}
        return {"livello": livello, "valore": nome}, None

    def leggi_pagina(self, pagina, parte="completa"):
        if pagina not in self.pagine:
            return {"errore": "pagina inesistente; pagine disponibili: %s" % ", ".join(sorted(self.pagine))}
        p = self.pagine[pagina]
        testo = {"frontmatter": p.testo_frontmatter, "prosa": p.prosa, "completa": p.testo_completo}.get(parte)
        if testo is None:
            return {"errore": "parte non valida: usare frontmatter, prosa oppure completa"}
        return {"pagina": pagina, "parte": parte, "testo": testo}

    def risolvi(self, pagina, misura, tempo=None, luogo=None, prodotto=None):
        if pagina not in self.pagine or not self.pagine[pagina].ha_dati:
            return {"errore": "la pagina '%s' non ha una sezione dati" % pagina}
        schema = self.risolutore.schema
        for dim, sel in (("tempo", tempo), ("luogo", luogo), ("prodotto", prodotto)):
            if sel and sel.get("livello") not in schema.gerarchie[dim]:
                return {"errore": "livello non valido per %s: %s (ammessi: %s)"
                                  % (dim, sel.get("livello"), ", ".join(schema.gerarchie[dim]))}
            if sel and sel["livello"] != schema.massimo[dim] and not sel.get("valore"):
                return {"errore": "manca il valore di %s" % dim}
        if tempo:
            tempo, errore = self._tempo_valido(tempo)
            if errore:
                return errore
        if luogo:
            luogo, errore = self._nome_valido("luogo", luogo)
            if errore:
                return errore
        if prodotto:
            prodotto, errore = self._nome_valido("prodotto", prodotto)
            if errore:
                return errore
        try:
            esito = self.risolutore.risolvi({"intento": "dato", "pagina": pagina, "misura": misura,
                                             "selezioni": {"tempo": tempo, "luogo": luogo, "prodotto": prodotto}})
        except contratto.ContrattoNonValido as e:
            return {"errore": "contratto non valido: %s" % e}
        except (ValueError, KeyError, esecutore_sql.QueryRifiutata) as e:
            return {"errore": "richiesta non valida: %s" % e}
        if esito["esito"] == "errore":
            return {"errore": "%s; misure disponibili: %s" % (esito["motivo"], ", ".join(esito["alternative"]))}
        if esito["esito"] in ("dati", "testo_e_dati") and esito["valore"] is None:
            # la query non ha trovato righe da cui calcolare la misura: non e' un valore pari a zero
            return {"esito": "nessun_valore", "fonte": esito["fonte"], "al": esito["al"],
                    "motivo": "nel database non ci sono dati da cui calcolare la misura per questa richiesta: "
                              "nessuna rilevazione nel periodo, oppure denominatore nullo"}
        return {k: esito.get(k) for k in ("esito", "valore", "fonte", "al", "livello", "assunzioni", "motivo",
                                          "alternative") if esito.get(k) not in (None, [])}

    def esegui_query(self, sql):
        try:
            righe = [list(r) for r in self.esecutore.esegui(sql)]
            esito = {"esito": "dati", "livello": 3, "fonte": "database", "motivo": "query scritta dal modello"}
            risposta = {"righe": righe}
        except esecutore_sql.QueryRifiutata as e:
            esito = {"esito": "errore", "livello": 3, "motivo": str(e)}
            risposta = {"errore": str(e)}
        self.risolutore.registra({"richiesta": {"strumento": "esegui_query", "sql": sql}, "esito": esito})
        return risposta

    def descrivi_tabella(self, tabella):
        try:
            return {"tabella": tabella, "colonne": self.esecutore.descrivi_tabella(tabella)}
        except esecutore_sql.QueryRifiutata as e:
            return {"errore": str(e)}

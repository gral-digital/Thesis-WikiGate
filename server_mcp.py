"""Adattatore che pubblica gli strumenti come server MCP.

Richiede l'SDK ufficiale di MCP, versione 2 (pacchetto `mcp`, Python 3.10 o successivo):

    pip install "mcp[cli]>=2,<3"
    python3 server_mcp.py                       # caso e-commerce, trasporto stdio
    CASO=base python3 server_mcp.py             # caso di base

Variabili d'ambiente:
- CASO: `ecommerce` (predefinito) oppure `base`; stabilisce la wiki, il database
  e la data di oggi predefiniti, gli stessi della prova sul caso;
- WIKI, DATABASE: cartella delle pagine e file SQLite, se diversi da quelli del caso;
- OGGI: data di oggi (AAAA-MM-GG) per il risolutore; per il caso e-commerce e'
  il 20 novembre 2026 come nella prova, perche' i dati sono fermi a quella data;
- REGISTRO: file JSON Lines in cui vengono annotate le decisioni (predefinito
  `risultati/decisioni.jsonl`); il lint lo legge per indicare le richieste che
  arrivano piu' spesso al terzo livello di affidabilita'.

Il risolutore usa il criterio della proposta, come la configurazione `proposta`
della prova. L'adattatore non contiene logica: ogni strumento chiama la funzione
corrispondente di `kbwiki.strumenti`, la stessa che la prova con il modello
chiama attraverso l'API e che i test esercitano. Come si verifica che il server
risponda e' scritto nel README, nella sezione sull'adattatore MCP.
"""
import json
import os
import sys
from datetime import date

RADICE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(RADICE, "src"))

from mcp.server import MCPServer  # noqa: E402

from kbwiki import config as C  # noqa: E402
from kbwiki.ecommerce import dati as dati_ecommerce  # noqa: E402
from kbwiki.strumenti import Strumenti  # noqa: E402

# per ciascun caso: cartella della wiki, database su cui si pongono le domande, data di oggi
CASI = {"ecommerce": (os.path.join("wiki", "ecommerce"), os.path.join("dati", "ecommerce_domande.sqlite"),
                      dati_ecommerce.OGGI),
        "base": (os.path.join("wiki", "v2"), os.path.join("dati", "stato_domande.sqlite"), C.DATA_DOMANDE)}

mcp = MCPServer("wiki-dati")
_strumenti = None


def _s():
    global _strumenti
    if _strumenti is None:
        caso = os.environ.get("CASO", "ecommerce")
        if caso not in CASI:
            raise SystemExit("CASO non valido: %s (ammessi: %s)" % (caso, ", ".join(CASI)))
        wiki, database, oggi = CASI[caso]
        if os.environ.get("OGGI"):
            oggi = date.fromisoformat(os.environ["OGGI"])
        registro = os.environ.get("REGISTRO", os.path.join(RADICE, "risultati", "decisioni.jsonl"))
        os.makedirs(os.path.dirname(os.path.abspath(registro)), exist_ok=True)
        _strumenti = Strumenti(os.environ.get("WIKI", os.path.join(RADICE, wiki)),
                               os.environ.get("DATABASE", os.path.join(RADICE, database)),
                               oggi=oggi, registro=registro)
    return _strumenti


def _json(risultato):
    """Il risultato con le date scritte come testo, come lo riceve il modello nella prova."""
    return json.loads(json.dumps(risultato, ensure_ascii=False, default=str))


@mcp.tool()
def leggi_pagina(pagina: str, parte: str = "completa") -> dict:
    """Legge una pagina della wiki. Con parte = frontmatter restituisce il solo contratto; con parte = prosa il
    testo senza le tabelle dei dati di sintesi; con parte = completa tutto."""
    return _json(_s().leggi_pagina(pagina, parte))


@mcp.tool()
def risolvi(pagina: str, misura: str, tempo: dict | None = None, luogo: dict | None = None,
            prodotto: dict | None = None) -> dict:
    """Valore di una misura dichiarata nel contratto di una pagina: dal testo se la vista e' compatibile e
    aggiornata, altrimenti dal database. Restituisce esito, valore, fonte, data di aggiornamento e assunzioni.
    Ogni dimensione e' un oggetto con livello e valore; omettere `tempo` se la domanda non indica il periodo."""
    return _json(_s().risolvi(pagina, misura, tempo, luogo, prodotto))


@mcp.tool()
def esegui_query(sql: str) -> dict:
    """Esegue una sola istruzione SELECT in sola lettura sulle tabelle del perimetro. Da usare per elenchi,
    classifiche e filtri che `risolvi` non copre."""
    return _json(_s().esegui_query(sql))


@mcp.tool()
def descrivi_tabella(tabella: str) -> dict:
    """Colonne e tipi di una tabella del perimetro, dal catalogo del database."""
    return _json(_s().descrivi_tabella(tabella))


if __name__ == "__main__":
    mcp.run()

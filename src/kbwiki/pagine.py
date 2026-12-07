"""Lettura e scrittura delle pagine della wiki (markdown con frontmatter YAML).

Una pagina con sezione dati contiene, dopo la prosa, una sezione "Dati di
sintesi" con una tabella per ciascuna vista del testo. Le tabelle sono precedute
da un marcatore `<!-- vista: nome -->` e riportano i mesi sulle righe e le aree
sulle colonne.
"""
import os
import re

from . import yamlmin

SEZIONE_DATI = "## Dati di sintesi"
_MARCATORE = re.compile(r"<!--\s*vista:\s*([a-z_]+)\s*-->")


# ------------------------------------------------------------------ numeri

def fmt_intero(n):
    return ("%d" % n).replace(",", ".")


def fmt_euro(x):
    """Importo in euro con i centesimi, in notazione italiana: 191.432,50."""
    s = "%.2f" % x
    intero, dec = s.split(".")
    gruppi = []
    while len(intero) > 3:
        gruppi.insert(0, intero[-3:])
        intero = intero[:-3]
    gruppi.insert(0, intero)
    return ".".join(gruppi) + "," + dec


def fmt_decimale(x, cifre=1):
    return ("%.*f" % (cifre, x)).replace(".", ",")


def leggi_numero(s):
    s = s.strip().replace("%", "").replace("€", "").strip()
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
        return float(s)
    return int(s.replace(".", "")) if s.replace(".", "").isdigit() else float(s)


# ------------------------------------------------------------------ pagine

class Pagina:
    def __init__(self, percorso, frontmatter, testo_frontmatter, corpo):
        self.percorso = percorso
        self.nome = os.path.splitext(os.path.basename(percorso))[0]
        self.frontmatter = frontmatter
        self.testo_frontmatter = testo_frontmatter
        self.corpo = corpo
        self.viste = _leggi_tabelle(corpo)

    @property
    def prosa(self):
        """Corpo della pagina senza la sezione dei dati di sintesi."""
        i = self.corpo.find(SEZIONE_DATI)
        return self.corpo if i < 0 else self.corpo[:i].rstrip() + "\n"

    @property
    def testo_completo(self):
        return "---\n%s\n---\n\n%s" % (self.testo_frontmatter, self.corpo)

    @property
    def ha_dati(self):
        return self.frontmatter.get("tipo") == "pagina_con_dati"


def leggi(percorso):
    with open(percorso, encoding="utf-8") as f:
        testo = f.read()
    if not testo.startswith("---\n"):
        return Pagina(percorso, {}, "", testo)
    fine = testo.index("\n---\n", 4)
    testo_fm = testo[4:fine]
    return Pagina(percorso, yamlmin.carica(testo_fm), testo_fm, testo[fine + 5:].lstrip("\n"))


def scrivi(percorso, frontmatter, corpo):
    os.makedirs(os.path.dirname(percorso), exist_ok=True)
    with open(percorso, "w", encoding="utf-8") as f:
        f.write("---\n%s\n---\n\n%s" % (yamlmin.scrivi(frontmatter), corpo.rstrip() + "\n"))


def tabella_markdown(mesi, aree, celle, formato):
    righe = ["| Mese | " + " | ".join(aree) + " |", "|---|" + "---:|" * len(aree)]
    for m in mesi:
        righe.append("| %s | " % m + " | ".join(formato(celle[(m, a)]) for a in aree) + " |")
    return "\n".join(righe)


def _leggi_tabelle(corpo):
    viste = {}
    righe = corpo.split("\n")
    i = 0
    while i < len(righe):
        m = _MARCATORE.search(righe[i])
        if not m:
            i += 1
            continue
        nome = m.group(1)
        i += 1
        while i < len(righe) and not righe[i].startswith("|"):
            i += 1
        intestazione = [c.strip() for c in righe[i].strip().strip("|").split("|")]
        aree = intestazione[1:]
        i += 2  # salta la riga di separazione
        celle = {}
        while i < len(righe) and righe[i].startswith("|"):
            campi = [c.strip() for c in righe[i].strip().strip("|").split("|")]
            for a, v in zip(aree, campi[1:]):
                celle[(campi[0], a)] = leggi_numero(v)
            i += 1
        viste[nome] = celle
    return viste


def carica_wiki(cartella):
    """Carica tutte le pagine di una cartella: {nome: Pagina}."""
    out = {}
    for nome in sorted(os.listdir(cartella)):
        if nome.endswith(".md"):
            p = leggi(os.path.join(cartella, nome))
            out[p.nome] = p
    return out

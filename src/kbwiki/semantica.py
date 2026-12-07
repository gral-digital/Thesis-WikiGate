"""Schema della wiki, periodi e generazione deterministica delle query.

Le gerarchie dei livelli, le colonne che identificano i membri di ciascun
livello e le relazioni tra tabelle sono dichiarate una sola volta nel
frontmatter di `schema.md`; le misure sono dichiarate nel contratto di ciascuna
pagina. A partire da queste dichiarazioni, `sql_misura` scrive la query per una
richiesta (misura, selezioni) senza l'intervento del modello linguistico.

La gerarchia del tempo e' calcolata sul calendario; le altre richiedono una
colonna per ogni livello, tranne il piu' aggregato.
"""
import calendar
from datetime import date


# Colonna delle viste riportate al livello massimo del luogo, cioe' senza suddivisione: un solo valore per mese.
ETICHETTA_TOTALE = "Totale"


class Schema:
    """Dichiarazioni globali della wiki, lette dal frontmatter di schema.md."""

    def __init__(self, frontmatter):
        self.gerarchie = frontmatter["gerarchie"]
        self.livelli = frontmatter.get("livelli", {})
        self.relazioni = [(r["da"], r["a"]) for r in frontmatter.get("relazioni", [])]
        self.caricamenti = frontmatter.get("registro_caricamenti")  # {tabella, identificativo, data} oppure None
        self.massimo = {d: liv[-1] for d, liv in self.gerarchie.items()}

    def piu_fine(self, dimensione, a, b):
        """Vero se il livello `a` e' strettamente piu' fine del livello `b`."""
        liv = self.gerarchie[dimensione]
        return liv.index(a) < liv.index(b)

    def tabella_livello(self, livello):
        return self.livelli[livello].split(".")[0]

    def colonna_luogo(self, livello):
        """Colonna che identifica i membri di un livello del luogo; al livello massimo, l'etichetta del totale."""
        return self.livelli[livello] if livello in self.livelli else "'%s'" % ETICHETTA_TOTALE

    def percorso_al_livello(self, tabella, livello):
        """Join dalla tabella alla tabella dei membri del livello; nessuno al livello massimo."""
        return self.percorso(tabella, self.tabella_livello(livello)) if livello in self.livelli else []

    def percorso(self, da, a, anche_inverso=False):
        """Join necessari per raggiungere la tabella `a` partendo da `da`.

        Segue le relazioni dalla tabella figlia alla tabella madre; con
        `anche_inverso` le percorre anche nel verso opposto (serve a risalire
        dalla riga modificata alla tabella dei fatti).
        """
        if da == a:
            return []
        coda, visti = [(da, [])], {da}
        while coda:
            tab, join = coda.pop(0)
            for figlia, madre in self.relazioni:
                tf, tm = figlia.split(".")[0], madre.split(".")[0]
                passi = []
                if tf == tab:
                    passi.append((tm, "%s ON %s = %s" % (tm, madre, figlia)))
                if anche_inverso and tm == tab:
                    passi.append((tf, "%s ON %s = %s" % (tf, figlia, madre)))
                for prossima, clausola in passi:
                    if prossima in visti:
                        continue
                    if prossima == a:
                        return join + [clausola]
                    visti.add(prossima)
                    coda.append((prossima, join + [clausola]))
        raise ValueError("nessuna relazione dichiarata tra %s e %s" % (da, a))

    def collegate(self, tabelle):
        """Tabelle raggiungibili dalle tabelle date seguendo le relazioni verso le tabelle madri."""
        out, coda = set(), list(tabelle)
        while coda:
            tab = coda.pop()
            for figlia, madre in self.relazioni:
                tm = madre.split(".")[0]
                if figlia.split(".")[0] == tab and tm not in out and tm not in tabelle:
                    out.add(tm)
                    coda.append(tm)
        return out

    def completa_livelli(self, dichiarati):
        """Aggiunge ai livelli dichiarati il livello massimo delle dimensioni non citate."""
        return {dim: dichiarati.get(dim, self.massimo[dim]) for dim in self.gerarchie}


# ------------------------------------------------------------------- tempo

def intervallo(livello, valore):
    """Primo e ultimo giorno (date) del periodo indicato."""
    if livello == "giorno":
        g = date.fromisoformat(valore)
        return g, g
    if livello == "mese":
        a, m = int(valore[:4]), int(valore[5:7])
        return date(a, m, 1), date(a, m, calendar.monthrange(a, m)[1])
    if livello == "trimestre":
        a, t = int(valore[:4]), int(valore[-1])
        m0 = 3 * (t - 1) + 1
        return date(a, m0, 1), date(a, m0 + 2, calendar.monthrange(a, m0 + 2)[1])
    if livello == "anno":
        a = int(valore)
        return date(a, 1, 1), date(a, 12, 31)
    raise ValueError("livello temporale sconosciuto: %s" % livello)


def mesi_tra(dal, al):
    """Elenco dei mesi 'AAAA-MM' compresi tra due mesi (estremi inclusi)."""
    a, m = int(dal[:4]), int(dal[5:7])
    out = []
    while "%04d-%02d" % (a, m) <= al:
        out.append("%04d-%02d" % (a, m))
        m += 1
        if m == 13:
            a, m = a + 1, 1
    return out


def mesi_del_periodo(livello, valore):
    """Mesi che compongono il periodo; None se il livello e' piu' fine del mese."""
    if livello == "giorno":
        return None
    d0, d1 = intervallo(livello, valore)
    return mesi_tra(d0.strftime("%Y-%m"), d1.strftime("%Y-%m"))


MESI_IT = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio",
           "agosto", "settembre", "ottobre", "novembre", "dicembre"]


def etichetta_periodo(livello, valore):
    if livello == "mese":
        return "%s %s" % (MESI_IT[int(valore[5:7]) - 1], valore[:4])
    if livello == "trimestre":
        return "%s trimestre %s" % (["primo", "secondo", "terzo", "quarto"][int(valore[-1]) - 1], valore[:4])
    if livello == "anno":
        return valore
    g = date.fromisoformat(valore)
    return "%d %s %d" % (g.day, MESI_IT[g.month - 1], g.year)


# ------------------------------------------------------- generazione delle query

def from_e_filtri(schema, tabella, colonna_tempo, selezioni, gia_unite=()):
    """Clausole di join, condizioni e parametri per le selezioni richieste su una tabella dei fatti."""
    join, dove, parametri = [], [], []
    sel_t = selezioni.get("tempo")
    if sel_t:
        d0, d1 = intervallo(sel_t["livello"], sel_t["valore"])
        dove.append("%s BETWEEN ? AND ?" % colonna_tempo)
        parametri += [d0.isoformat(), d1.isoformat()]
    for dim in schema.gerarchie:
        sel = selezioni.get(dim)
        if dim == "tempo" or not sel or sel["livello"] == schema.massimo[dim]:
            continue
        colonna = schema.livelli[sel["livello"]]
        for j in schema.percorso(tabella, colonna.split(".")[0]):
            if j not in join and j.split(" ON ")[0] not in gia_unite:
                join.append(j)
        dove.append("%s = ?" % colonna)
        parametri.append(sel["valore"])
    return join, dove, parametri


def sql_misura_raggruppata(schema, misure, nome, livello_luogo, dal, al):
    """Query che calcola un flusso per mese e per membro di un livello del luogo, nel periodo [dal, al].

    E' la forma raggruppata della query generata dalla definizione della misura:
    il lint la confronta con la query verificata che ha prodotto la vista.
    """
    m = misure[nome]
    colonna = schema.colonna_luogo(livello_luogo)
    sql = "SELECT strftime('%%Y-%%m', %s) AS mese, %s AS luogo, %s FROM %s" % (
        m["tempo"], colonna, m["espressione"], m["tabella"])
    for j in schema.percorso_al_livello(m["tabella"], livello_luogo):
        sql += " JOIN %s" % j
    return sql + " WHERE %s BETWEEN ? AND ? GROUP BY 1, 2" % m["tempo"], [dal, al]


def sql_misura(schema, misure, nome, selezioni):
    """Query (testo, parametri) che calcola la misura `nome` per le selezioni date.

    `misure` e' la sezione `misure` del contratto. Un rapporto viene calcolato
    come numeratore / denominatore in un'unica istruzione.
    """
    m = misure[nome]
    if m["tipo"] == "rapporto":
        sn, pn = sql_misura(schema, misure, m["numeratore"], selezioni)
        sd, pd = sql_misura(schema, misure, m["denominatore"], selezioni)
        return "SELECT (%s) * 1.0 / NULLIF((%s), 0)" % (sn, sd), pn + pd
    join, dove, parametri = from_e_filtri(schema, m["tabella"], m["tempo"], selezioni)
    sql = "SELECT %s FROM %s" % (m["espressione"], m["tabella"])
    for j in join:
        sql += " JOIN %s" % j
    if dove:
        sql += " WHERE " + " AND ".join(dove)
    return sql, parametri

"""Valori veri ed esiti corretti, ricavati dai dati in modo indipendente dalla procedura valutata.

I valori veri sono calcolati in Python sulle righe grezze del database. Il
modulo non importa nulla dal pacchetto della proposta: non usa ne' le query
generate dal contratto, ne' il modulo delle viste, ne' il calcolo dei periodi.
Un errore nella generazione delle query, nelle regole di derivazione o negli
intervalli di date emerge quindi come discordanza. L'esito corretto di una
domanda che chiede un dato e' "testo" se e solo se il valore ricavabile dalla
pagina coincide con il valore vero sullo stato corrente del database, altrimenti
e' la discesa.
"""
import sqlite3
from datetime import date, timedelta


# ----------------------------------------------------------------- periodi

def periodo(livello, valore):
    """Primo e ultimo giorno del periodo, come stringhe AAAA-MM-GG."""
    if livello == "giorno":
        return valore, valore
    if livello == "mese":
        anno, primo, ultimo = int(valore[:4]), int(valore[5:7]), int(valore[5:7])
    elif livello == "trimestre":
        anno, t = int(valore[:4]), int(valore[-1])
        primo, ultimo = 3 * t - 2, 3 * t
    elif livello == "anno":
        anno, primo, ultimo = int(valore), 1, 12
    else:
        raise ValueError(livello)
    dopo = date(anno + 1, 1, 1) if ultimo == 12 else date(anno, ultimo + 1, 1)
    return date(anno, primo, 1).isoformat(), (dopo - timedelta(days=1)).isoformat()


def ultimo_mese_chiuso(oggi):
    """Mese AAAA-MM che precede quello della data indicata: il periodo predefinito atteso."""
    return "%04d-12" % (oggi.year - 1) if oggi.month == 1 else "%04d-%02d" % (oggi.year, oggi.month - 1)


def mesi(livello, valore):
    """Mesi AAAA-MM che compongono il periodo; None per un giorno."""
    if livello == "giorno":
        return None
    d0, d1 = periodo(livello, valore)
    return ["%s-%02d" % (d0[:4], m) for m in range(int(d0[5:7]), int(d1[5:7]) + 1)]


class Dati:
    """Righe grezze del database, caricate una volta."""

    def __init__(self, percorso_db):
        conn = sqlite3.connect("file:%s?mode=ro" % percorso_db, uri=True)
        punti = {r[0]: (r[1], r[2]) for r in conn.execute("SELECT id, nome, area_id FROM punti_vendita")}
        aree = dict(conn.execute("SELECT id, nome FROM aree"))
        articoli = {r[0]: (r[1], r[2]) for r in conn.execute("SELECT id, nome, categoria FROM articoli")}
        self.ordini = {}
        for oid, giorno, pid, aid, importo in conn.execute(
                "SELECT id, data_consegna, punto_vendita_id, articolo_id, importo FROM ordini"):
            self.ordini[oid] = {"giorno": giorno, "punto_vendita": punti[pid][0], "area": aree[punti[pid][1]],
                                "articolo": articoli[aid][0], "categoria": articoli[aid][1],
                                "centesimi": int(round(importo * 100))}
        self.resi = []
        for oid, giorno, motivo in conn.execute("SELECT ordine_id, data_reso, motivo FROM resi"):
            o = self.ordini[oid]
            self.resi.append({"giorno": giorno, "punto_vendita": o["punto_vendita"], "area": o["area"],
                              "articolo": o["articolo"], "categoria": o["categoria"], "motivo": motivo})
        conn.close()

    @staticmethod
    def _filtra(righe, selezioni):
        d0, d1 = periodo(selezioni["tempo"]["livello"], selezioni["tempo"]["valore"])
        luogo, prodotto = selezioni["luogo"], selezioni["prodotto"]
        for r in righe:
            if not (d0 <= r["giorno"] <= d1):
                continue
            if luogo["livello"] != "nazione" and r[luogo["livello"]] != luogo["valore"]:
                continue
            if prodotto["livello"] != "tutti" and r[prodotto["livello"]] != prodotto["valore"]:
                continue
            yield r

    def valore(self, misura, selezioni):
        if misura == "numero_resi":
            return sum(1 for _ in self._filtra(self.resi, selezioni))
        if misura == "numero_ordini":
            return sum(1 for _ in self._filtra(self.ordini.values(), selezioni))
        if misura == "fatturato":
            return sum(o["centesimi"] for o in self._filtra(self.ordini.values(), selezioni)) / 100.0
        if misura == "tasso_reso":
            den = self.valore("numero_ordini", selezioni)
            return self.valore("numero_resi", selezioni) / den if den else None
        raise ValueError(misura)

    def fuori_classe(self, specifica, selezioni):
        tipo = specifica["tipo"]
        if tipo == "resi_per_motivo":
            return sum(1 for r in self._filtra(self.resi, selezioni) if r["motivo"] == specifica["motivo"])
        if tipo == "ordini_sopra_soglia":
            return sum(1 for o in self._filtra(self.ordini.values(), selezioni)
                       if o["centesimi"] > specifica["soglia"] * 100)
        if tipo == "articolo_con_piu_resi":
            conteggi = {}
            for r in self._filtra(self.resi, selezioni):
                conteggi[r["articolo"]] = conteggi.get(r["articolo"], 0) + 1
            if not conteggi:
                return None
            massimo = max(conteggi.values())
            return sorted(a for a, n in conteggi.items() if n == massimo)[0]
        raise ValueError(tipo)


# ------------------------------------------------ valore ricavabile dalla pagina

def _in_unita(valore, unita):
    if unita == "percento":
        return valore * 100.0
    if unita == "migliaia_euro":
        return valore / 1000.0
    return valore


def valore_dalla_pagina(pagina, misura, selezioni):
    """Valore di riferimento ricavabile dalle tabelle della pagina, oppure None.

    Restituisce (valore, unita, decimali). Implementazione indipendente dal
    modulo delle viste: lettura diretta, somma di misure additive, rapporto tra
    le somme dei componenti quando la pagina li riporta. I membri del luogo sono
    quelli delle colonne delle tabelle della pagina.
    """
    fm = pagina.frontmatter
    if "contratto" in fm:
        dichiarate = {v["misura"]: (v["periodo"]["dal"], v["periodo"]["al"], None, None)
                      for v in fm["contratto"]["viste_testo"]}
    else:
        dichiarate = {}
        for v in fm["viste_testo"]:
            dal, al = [x.strip() for x in v["periodo"].split("/")]
            dichiarate[v["misura"]] = (dal, al, v.get("unita"), v.get("decimali"))
    if selezioni["tempo"]["livello"] == "giorno" or selezioni["luogo"]["livello"] == "punto_vendita" \
            or selezioni["prodotto"]["livello"] != "tutti":
        return None
    richiesti = mesi(selezioni["tempo"]["livello"], selezioni["tempo"]["valore"])

    def aree(nome):
        if selezioni["luogo"]["livello"] == "nazione":
            return sorted({a for _m, a in pagina.viste[nome]})
        return [selezioni["luogo"]["valore"]]

    def somma(nome):
        if nome not in dichiarate:
            return None
        dal, al = dichiarate[nome][:2]
        if any(m < dal or m > al for m in richiesti):
            return None
        valori = [pagina.viste[nome][(m, a)] for m in richiesti for a in aree(nome)]
        return round(sum(valori), 2) if any(isinstance(v, float) for v in valori) else sum(valori)

    if misura == "tasso_reso":
        if "tasso_reso" in dichiarate:  # rapporto memorizzato: solo al livello a cui e' scritto
            if len(richiesti) != 1 or selezioni["luogo"]["livello"] != "area":
                return None
            dal, al, unita, decimali = dichiarate["tasso_reso"]
            if richiesti[0] < dal or richiesti[0] > al:
                return None
            return pagina.viste["tasso_reso"][(richiesti[0], selezioni["luogo"]["valore"])], unita, decimali
        num, den = somma("numero_resi"), somma("numero_ordini")
        if num is None or den is None or not den:
            return None
        return num / den, None, None
    v = somma(misura)
    if v is None:
        return None
    return v, dichiarate[misura][2], dichiarate[misura][3]


def coincide(valore, vero, unita=None, decimali=None):
    """Confronto tra un valore e il valore vero, alla precisione con cui il valore e' riportato."""
    if valore is None or vero is None:
        return valore is None and vero is None
    if decimali is not None:
        return abs(round(valore, decimali) - round(_in_unita(vero, unita), decimali)) < 10 ** (-decimali - 3)
    if isinstance(vero, str) or isinstance(valore, str):
        return valore == vero
    return abs(valore - vero) <= 1e-9 * max(1.0, abs(vero)) + (0.005 if abs(vero) > 1000 else 0.0)


def esito_corretto(domanda, pagina, dati, oggi):
    """Esito corretto e valore vero di una domanda. Restituisce un dizionario."""
    r = domanda["richiesta"]
    if r["intento"] == "concetto":
        return {"esito": "testo", "vero": None}
    if r["intento"] == "fuori_classe":
        return {"esito": "dati", "vero": dati.fuori_classe(r["specifica"], r["selezioni"])}
    if r["selezioni"]["tempo"] is None:
        return {"esito": "chiarimento", "vero": None}
    vero = dati.valore(r["misura"], r["selezioni"])
    dal_testo = valore_dalla_pagina(pagina, r["misura"], r["selezioni"])
    nel_testo = dal_testo is not None and coincide(dal_testo[0], vero, dal_testo[1], dal_testo[2])
    if r["intento"] == "ibrido":
        return {"esito": "testo" if nel_testo else "testo_e_dati", "vero": vero}
    return {"esito": "testo" if nel_testo else "dati", "vero": vero, "ricavabile": dal_testo is not None}

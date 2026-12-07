"""Insieme di valutazione: domande generate da modelli di frase, con l'interpretazione di riferimento.

Ogni domanda e' accompagnata dalla richiesta che un'interpretazione corretta
produrrebbe (intento, pagina, misura, selezioni). Le categorie coprono i casi
distinti nel capitolo 7. Nei mesi richiesti dalla categoria B gli ultimi tre
mesi coperti dalle viste hanno peso triplo, perche' le domande di un ufficio
commerciale riguardano piu' spesso i periodi recenti.
"""
import random

from kbwiki import config as C
from kbwiki import semantica

SEME_DOMANDE = 7
PAGINA_RESI = "resi-e-rimborsi"
PAGINA_VENDITE = "andamento-vendite-per-area"
PAGINA_DI = {"tasso_reso": PAGINA_RESI, "numero_resi": PAGINA_RESI, "fatturato": PAGINA_VENDITE}

CONCETTUALI = [
    ("Come si calcola il tasso di reso?", "glossario-indicatori"),
    ("Che cosa si intende per fatturato?", "glossario-indicatori"),
    ("Entro quanti giorni il cliente può restituire un articolo?", "politica-di-reso"),
    ("Qual è la procedura di rimborso?", "politica-di-reso"),
    ("Entro quanti giorni viene disposto il rimborso?", "politica-di-reso"),
    ("Quali sono i motivi di reso previsti dal gestionale?", "politica-di-reso"),
    ("Chi paga le spese di restituzione in caso di ripensamento?", "politica-di-reso"),
    ("Il fatturato tiene conto dei rimborsi dei resi?", "glossario-indicatori"),
    ("Perché il tasso di reso di un trimestre non è la media dei tassi mensili?", "glossario-indicatori"),
    ("Che cos'è una rettifica dell'importo?", "glossario-indicatori"),
    ("Quando un mese si considera consolidato?", "glossario-indicatori"),
    ("A quale area viene attribuito un reso?", "glossario-indicatori"),
    ("Quanti motivi di reso prevede il gestionale?", "politica-di-reso"),
    ("Quanto dura la garanzia legale?", "politica-di-reso"),
    ("Si può restituire per ripensamento un articolo personalizzato?", "politica-di-reso"),
    ("Perché i resi aumentano a gennaio?", PAGINA_RESI),
    ("Qual è la categoria con il tasso di reso più alto?", PAGINA_RESI),
    ("Perché il fatturato scende ad agosto?", PAGINA_VENDITE),
    ("Qual è l'area con il fatturato più alto?", PAGINA_VENDITE),
    ("Perché i valori dei resi degli ultimi mesi possono cambiare dopo la compilazione?", PAGINA_RESI),
]

MODELLI = {
    "tasso_reso": ["Qual è stato il tasso di reso %(dove)s %(quando)s?",
                   "A quanto è arrivato il tasso di reso %(dove)s %(quando)s?"],
    "numero_resi": ["Quanti resi ci sono stati %(dove)s %(quando)s?",
                    "Qual è stato il numero di resi %(dove)s %(quando)s?"],
    "fatturato": ["A quanto ammonta il fatturato %(dove)s %(quando)s?",
                  "Quanto si è fatturato %(dove)s %(quando)s?"],
}
MODELLI_SENZA_PERIODO = {
    "tasso_reso": "Com'è andato il tasso di reso %(dove)s?",
    "numero_resi": "Quanti resi ci sono stati %(dove)s?",
    "fatturato": "Quanto si è fatturato %(dove)s?",
}


def _quando(livello, valore):
    etichetta = semantica.etichetta_periodo(livello, valore)
    if livello == "mese":
        return ("ad " if etichetta[0] in "aeiou" else "a ") + etichetta
    if livello == "trimestre":
        return "nel " + etichetta
    if livello == "giorno":
        return ("l'" if etichetta.split()[0] in ("1", "8", "11") else "il ") + etichetta
    return "nel " + etichetta


def _dove(livello, valore, categoria=None):
    if livello == "nazione":
        base = "in Italia"
    elif livello == "area":
        base = C.PREPOSIZIONE_AREA[valore]
    else:
        base = "nel punto vendita " + valore
    return base


def _selezioni(tempo=None, luogo=None, prodotto=None):
    return {"tempo": tempo, "luogo": luogo or {"livello": "nazione", "valore": C.NAZIONE},
            "prodotto": prodotto or {"livello": "tutti"}}


def genera(seme=SEME_DOMANDE, viste_dal=None, viste_al=None):
    """Genera le domande. All'interno di ogni categoria le richieste sono tutte diverse tra loro."""
    rng = random.Random(seme)
    viste_dal, viste_al = viste_dal or C.VISTE_DAL, viste_al or C.VISTE_AL
    mesi_viste = semantica.mesi_tra(viste_dal, viste_al)
    pesi_mesi = [3 if i >= len(mesi_viste) - 3 else 1 for i in range(len(mesi_viste))]
    misure = ["tasso_reso", "numero_resi", "fatturato"]
    domande, firme = [], set()

    def conta(cat):
        return sum(1 for x in domande if x["categoria"] == cat)

    def aggiungi(cat, testo, pagina, intento, misura=None, selezioni=None, **extra):
        firma = (cat, misura, repr(selezioni), repr(extra.get("specifica")), testo if intento == "concetto" else "")
        if firma in firme:
            return False
        firme.add(firma)
        domande.append({"id": "%s%03d" % (cat, 1 + conta(cat)), "categoria": cat, "testo": testo,
                        "richiesta": dict({"intento": intento, "pagina": pagina, "misura": misura,
                                           "selezioni": selezioni}, **extra)})
        return True

    def scegli_mese():
        x, acc = rng.random() * sum(pesi_mesi), 0
        for m, w in zip(mesi_viste, pesi_mesi):
            acc += w
            if x < acc:
                return m
        return mesi_viste[-1]

    def domanda_valore(cat, misura, tempo, luogo, prodotto=None, testo=None):
        dove = _dove(luogo["livello"], luogo.get("valore"))
        testo = testo or rng.choice(MODELLI[misura]) % {"dove": dove, "quando": _quando(**tempo)}
        return aggiungi(cat, testo, PAGINA_DI[misura], "dato", misura, _selezioni(tempo, luogo, prodotto))

    def riempi(cat, n, genera_una):
        k = 0
        while conta(cat) < n:
            genera_una(k)
            k += 1
            assert k < 20 * n, "impossibile generare %d richieste distinte per la categoria %s" % (n, cat)

    # A. Definizioni, procedure e spiegazioni
    for testo, pagina in CONCETTUALI:
        aggiungi("A", testo, pagina, "concetto")

    # B. Valore al livello riportato nel testo
    riempi("B", 50, lambda k: domanda_valore(
        "B", misure[k % 3], {"livello": "mese", "valore": scegli_mese()},
        {"livello": "area", "valore": rng.choice(C.AREE)}))

    # C. Periodo successivo alla compilazione
    riempi("C", 25, lambda k: domanda_valore(
        "C", misure[k % 3], {"livello": "mese", "valore": rng.choice(["2026-10", "2026-11"])},
        {"livello": "area", "valore": rng.choice(C.AREE)}))

    # D. Dettaglio piu' fine di quello del testo
    def dettaglio(k):
        m, mese, area = misure[k % 3], scegli_mese(), rng.choice(C.AREE)
        tipo = (k // 3) % 3
        if tipo == 0:   # punto vendita
            pv = "%s %d" % (area, rng.randint(1, C.PUNTI_PER_AREA))
            domanda_valore("D", m, {"livello": "mese", "valore": mese}, {"livello": "punto_vendita", "valore": pv})
        elif tipo == 1:  # categoria di prodotto
            cat = rng.choice(C.CATEGORIE)
            tempo = {"livello": "mese", "valore": mese}
            testo = (rng.choice(MODELLI[m]) % {"dove": C.PREPOSIZIONE_AREA[area], "quando": _quando(**tempo)}
                     ).replace("?", " per la categoria %s?" % cat.lower())
            domanda_valore("D", m, tempo, {"livello": "area", "valore": area},
                           {"livello": "categoria", "valore": cat}, testo=testo)
        else:            # singolo giorno
            d0, d1 = semantica.intervallo("mese", mese)
            giorno = d0.replace(day=rng.randint(1, d1.day)).isoformat()
            domanda_valore("D", m, {"livello": "giorno", "valore": giorno}, {"livello": "area", "valore": area})

    riempi("D", 25, dettaglio)

    # E, F. Aggregazione a un livello piu' alto di quello del testo
    trimestri = [t for t in ("2025-T4", "2026-T1", "2026-T2", "2026-T3")
                 if all(viste_dal <= m <= viste_al for m in semantica.mesi_del_periodo("trimestre", t))]

    def aggregata(cat, m, k):
        tipo = k % 3
        if tipo == 0:    # trimestre e area
            domanda_valore(cat, m, {"livello": "trimestre", "valore": rng.choice(trimestri)},
                           {"livello": "area", "valore": rng.choice(C.AREE)})
        elif tipo == 1:  # mese e nazione
            domanda_valore(cat, m, {"livello": "mese", "valore": scegli_mese()},
                           {"livello": "nazione", "valore": C.NAZIONE})
        else:            # trimestre e nazione
            domanda_valore(cat, m, {"livello": "trimestre", "valore": rng.choice(trimestri)},
                           {"livello": "nazione", "valore": C.NAZIONE})

    riempi("E", 25, lambda k: aggregata("E", ["numero_resi", "fatturato"][(k // 3) % 2], k))
    riempi("F", 20, lambda k: aggregata("F", "tasso_reso", k))

    # G. Periodo anteriore a quello coperto dalle viste
    prima = [m for m in semantica.mesi_tra(C.DATA_INIZIO.strftime("%Y-%m"), "2025-09") if m < viste_dal]
    riempi("G", 15, lambda k: domanda_valore(
        "G", misure[k % 3], {"livello": "mese", "valore": rng.choice(prima)},
        {"livello": "area", "valore": rng.choice(C.AREE)}))

    # H. Periodo mancante: tutte le combinazioni di misura e area
    for m in misure:
        for area in C.AREE:
            aggiungi("H", MODELLI_SENZA_PERIODO[m] % {"dove": C.PREPOSIZIONE_AREA[area]}, PAGINA_DI[m],
                     "dato", m, _selezioni(None, {"livello": "area", "valore": area}))

    # I. Richieste non esprimibili come misura e livelli (elenchi, filtri su altri attributi)
    def non_esprimibile(k):
        area, mese = rng.choice(C.AREE), scegli_mese()
        d0, d1 = [d.isoformat() for d in semantica.intervallo("mese", mese)]
        dove, quando = C.PREPOSIZIONE_AREA[area], _quando("mese", mese)
        comune = ("JOIN punti_vendita ON punti_vendita.id = ordini.punto_vendita_id "
                  "JOIN aree ON aree.id = punti_vendita.area_id ")
        tipo = k % 3
        if tipo == 0:
            motivo = rng.choice(C.MOTIVI_RESO)
            testo = "Quanti resi con motivo \u201c%s\u201d ci sono stati %s %s?" % (motivo, dove, quando)
            sql = ("SELECT COUNT(*) FROM resi JOIN ordini ON ordini.id = resi.ordine_id " + comune +
                   "WHERE resi.data_reso BETWEEN ? AND ? AND aree.nome = ? AND resi.motivo = ?")
            par, pagina, spec = [d0, d1, area, motivo], PAGINA_RESI, {"tipo": "resi_per_motivo", "motivo": motivo}
        elif tipo == 1:
            soglia = rng.choice([300, 500, 800])
            testo = "Quanti ordini sopra i %d euro sono stati consegnati %s %s?" % (soglia, dove, quando)
            sql = ("SELECT COUNT(*) FROM ordini " + comune +
                   "WHERE ordini.data_consegna BETWEEN ? AND ? AND aree.nome = ? AND ordini.importo > ?")
            par, pagina, spec = [d0, d1, area, soglia], PAGINA_VENDITE, {"tipo": "ordini_sopra_soglia",
                                                                        "soglia": soglia}
        else:
            testo = "Qual è l'articolo con più resi %s %s?" % (dove, quando)
            sql = ("SELECT articoli.nome, COUNT(*) AS n FROM resi JOIN ordini ON ordini.id = resi.ordine_id "
                   "JOIN articoli ON articoli.id = ordini.articolo_id " + comune +
                   "WHERE resi.data_reso BETWEEN ? AND ? AND aree.nome = ? "
                   "GROUP BY articoli.nome ORDER BY n DESC, articoli.nome LIMIT 1")
            par, pagina, spec = [d0, d1, area], PAGINA_RESI, {"tipo": "articolo_con_piu_resi"}
        aggiungi("I", testo, pagina, "fuori_classe", None,
                 _selezioni({"livello": "mese", "valore": mese}, {"livello": "area", "valore": area}),
                 sql_libero=sql, parametri_sql=par, specifica=spec)

    riempi("I", 15, non_esprimibile)

    # J. Domande ibride: un valore e la sua spiegazione
    ibride = [("tasso_reso", "2026-09", "Lazio",
               "Perché il tasso di reso del Lazio è salito a settembre 2026, e a quanto è arrivato?")]
    for area in C.AREE:
        ibride.append(("fatturato", "2026-08", area,
                       "Quanto si è fatturato %s ad agosto 2026, e perché è più basso degli altri mesi?"
                       % C.PREPOSIZIONE_AREA[area]))
        ibride.append(("numero_resi", "2026-01", area,
                       "Quanti resi ci sono stati %s a gennaio 2026, e perché sono più di quelli di dicembre?"
                       % C.PREPOSIZIONE_AREA[area]))
    for area in C.AREE[:4]:
        ibride.append(("fatturato", "2025-12", area,
                       "A quanto ammonta il fatturato %s a dicembre 2025, e come si spiega il picco?"
                       % C.PREPOSIZIONE_AREA[area]))
    for m, mese, area, testo in ibride:
        if viste_dal <= mese <= viste_al:
            aggiungi("J", testo, PAGINA_DI[m], "ibrido", m,
                     _selezioni({"livello": "mese", "valore": mese}, {"livello": "area", "valore": area}))
    return domande


CATEGORIE = {
    "A": "Definizioni, procedure e spiegazioni",
    "B": "Valore al livello riportato nel testo",
    "C": "Periodo successivo alla compilazione",
    "D": "Dettaglio più fine di quello del testo",
    "E": "Aggregazione di misure additive",
    "F": "Aggregazione del tasso di reso",
    "G": "Periodo anteriore alle viste",
    "H": "Periodo mancante",
    "I": "Elenchi e filtri non dichiarati",
    "J": "Valore con spiegazione",
}

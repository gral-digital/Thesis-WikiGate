"""Analisi di sensibilita' della valutazione controllata.

Uso, dalla radice del repository (dopo `python3 -m valutazione.esegui`):

    python3 -m valutazione.sensibilita

Analisi:
1. dimensione dello schema: token per domanda al crescere delle colonne;
2. copertura delle viste: numero di mesi riportati nel testo;
3. freschezza: celle superate in funzione dei giorni trascorsi dalla compilazione
   e dell'eta' del mese, su piu' semi;
4. esposizione agli errori di generazione SQL;
5. convenienza del controllo di freschezza rispetto alla discesa;
6. errori di derivazione: media dei rapporti e somma di valori arrotondati;
7. ripetizione del confronto su altre istanze (altri semi), a parita' di date e
   di domande.
"""
import csv
import json
import os
import sqlite3
import sys
import tempfile
from datetime import timedelta

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RADICE, "src"))

from kbwiki import compila_wiki, config as C, genera_dati, lint, semantica  # noqa: E402

from valutazione import configurazioni, costi, esegui, verita  # noqa: E402

COLONNE = [31, 60, 100, 150, 200, 300, 500, 1000, 3000]
MESI_COPERTI = [3, 6, 12, 24, 33]
GIORNI = [5, 10, 20, 30, 45, 60, 90, 120]
SEMI = 200
SEMI_CONFRONTO = 20


def schema(p):
    """Token per domanda al variare del numero di colonne dello schema.

    Le tabelle sintetiche sono aggiunte allo schema letto dal modello, non al
    database; l'indice della wiki cresce di una riga ogni quaranta colonne.
    """
    out = []
    for n in COLONNE:
        testi = esegui.testi_per_costi(RADICE, p["db_t1"], colonne_extra=n - 31)
        riga = {"colonne": costi.conta_colonne(testi.ddl), "token_schema": costi.tok(testi.ddl),
                "token_indice": costi.tok(testi.indice)}
        for nome in ("solo_database", "router", "proposta_v1", "proposta_v2"):
            righe, _ = configurazioni.esegui(nome, p["domande"], p["wiki"], p["db_t1"], p["dati"],
                                             C.DATA_DOMANDE, testi)
            riga[nome] = configurazioni.riepilogo(righe)["token_totali"]
        out.append(riga)
    # numero di colonne oltre il quale la proposta costa meno: interpolazione lineare
    # tra i due punti consecutivi in cui la differenza cambia segno
    pareggio = {}
    for nome in ("solo_database", "router"):
        pareggio[nome] = None
        for a, b in zip(out, out[1:]):
            da, db = a["proposta_v2"] - a[nome], b["proposta_v2"] - b[nome]
            if da > 0 >= db:
                pareggio[nome] = a["colonne"] + (b["colonne"] - a["colonne"]) * da / (da - db)
                break
    return {"punti": out, "pareggio_colonne": pareggio}


def copertura(p):
    """Effetto del numero di mesi riportati nel testo, a parita' di domande."""
    out = []
    conn = sqlite3.connect(p["db_t0"])
    testi = esegui.testi_per_costi(RADICE, p["db_t1"])
    tutti = semantica.mesi_tra(C.DATA_INIZIO.strftime("%Y-%m"), C.VISTE_AL)
    for k in MESI_COPERTI:
        dal = tutti[-k]
        with tempfile.TemporaryDirectory() as tmp:
            wiki = {v: compila_wiki.compila(conn, os.path.join(tmp, "v%d" % v), v, dal=dal, al=C.VISTE_AL)
                    for v in (2, 1)}
            riga = {"mesi": k, "dal": dal}
            for nome in ("proposta_v1", "proposta_v2"):
                righe, _ = configurazioni.esegui(nome, p["domande"], wiki, p["db_t1"], p["dati"],
                                                 C.DATA_DOMANDE, testi)
                r = configurazioni.riepilogo(righe)
                riga[nome] = {"token_totali": r["token_totali"], "dal_testo": r["risposte_livello_1"],
                              "query_complete": r["query_complete"], "query_controllo": r["query_controllo"],
                              "risposte_corrette": r["risposte_corrette"]}
            riga["token_pagina_resi"] = {v: costi.tok(wiki[v]["resi-e-rimborsi"].testo_completo)
                                         for v in (2, 1)}
            out.append(riga)
    conn.close()
    return out


def freschezza(semi=SEMI):
    """Celle superate dopo la compilazione, su piu' semi, senza costruire il database."""
    mesi = semantica.mesi_tra(C.VISTE_DAL, C.VISTE_AL)
    tc = C.DATA_COMPILAZIONE
    per_giorni = {g: {"fatturato": [], "numero_resi": []} for g in GIORNI}
    per_eta = {"fatturato": [0] * len(mesi), "numero_resi": [0] * len(mesi)}
    almeno_una = {"fatturato": 0, "numero_resi": 0}
    for s in range(semi):
        ev = genera_dati.genera_eventi(C.SEME + 1000 + s, orizzonte=tc + timedelta(days=1))
        ordine = {o[0]: o for o in ev["ordini"]}
        area_di_punto = {pt[0]: C.AREE[pt[2] - 1] for pt in ev["punti"]}
        cambi = {"fatturato": [], "numero_resi": []}  # (mese, area, giorni dalla compilazione)
        for oid, _nuovo, quando in ev["rettifiche"]:
            if quando > tc:
                o = ordine[oid]
                cambi["fatturato"].append((o[1].strftime("%Y-%m"), area_di_punto[o[2]], (quando - tc).days))
        for _rid, oid, data_reso, _motivo, _rimb, registrato in ev["resi"]:
            if registrato > tc and data_reso <= tc:
                o = ordine[oid]
                cambi["numero_resi"].append((data_reso.strftime("%Y-%m"), area_di_punto[o[2]],
                                             (registrato - tc).days))
        for misura, elenco in cambi.items():
            for g in GIORNI:
                celle = {(m, a) for m, a, giorni in elenco if giorni <= g and m in mesi}
                per_giorni[g][misura].append(len(celle))
            celle20 = {(m, a) for m, a, giorni in elenco if giorni <= 20 and m in mesi}
            if celle20:
                almeno_una[misura] += 1
            for i, m in enumerate(mesi):
                per_eta[misura][i] += sum(1 for c in celle20 if c[0] == m)

    def stat(v):
        media = sum(v) / len(v)
        var = sum((x - media) ** 2 for x in v) / (len(v) - 1)
        return {"media": media, "dev_std": var ** 0.5, "min": min(v), "max": max(v)}

    return {
        "semi": semi, "celle_per_vista": len(mesi) * len(C.AREE),
        "celle_superate_per_giorni": {str(g): {m: stat(v) for m, v in d.items()}
                                      for g, d in per_giorni.items()},
        # probabilita' che una cella sia superata entro 20 giorni, per eta' del mese alla compilazione
        "probabilita_per_mese_a_20_giorni": {
            m: [{"mese": mese, "eta_mesi": len(mesi) - i, "probabilita": n / (semi * len(C.AREE))}
                for i, (mese, n) in enumerate(zip(mesi, v))] for m, v in per_eta.items()},
        "quota_semi_con_almeno_una_cella_a_20_giorni": {m: n / semi for m, n in almeno_una.items()},
    }


def esposizione(dettaglio):
    """Risposte corrette attese se una query scritta dal modello e' sbagliata con probabilita' e.

    L'errore si applica alle sole risposte che oggi sono corrette e dipendono da
    una query scritta dal modello (livello 3). `dettaglio` sono le righe di
    `risultati/dettaglio.csv`.
    """
    out = []
    for e in (0.0, 0.05, 0.10, 0.20, 0.30, 0.50):
        riga = {"errore_sql": e}
        for nome in ("solo_database", "router", "wiki_discesa_sempre", "proposta_v1", "proposta_v2"):
            righe = [r for r in dettaglio if r["configurazione"] == nome]
            attese = sum((1 - e) if r["livello"] == "3" else 1.0
                         for r in righe if r["risposta_corretta"] == "True")
            riga[nome] = attese / len(righe)
        out.append(riga)
    return out


def convenienza(riepiloghi):
    """Rapporto massimo tra costo del controllo e costo della discesa per cui il testo conviene.

    Le discese evitate da una configurazione sono le sue risposte tratte dal
    testo: senza la risposta dal testo, ciascuna avrebbe richiesto una query.
    """
    out = {}
    for nome in ("proposta_v2", "v2_per_domanda", "v2_per_domanda_senza_consolidamento", "proposta_v1"):
        r = riepiloghi[nome]
        evitate = r["risposte_livello_1"]
        out[nome] = {"discese_evitate": evitate, "query_controllo": r["query_controllo"],
                     "letture_registri": r["letture_registri"],
                     "soglia": evitate / r["query_controllo"] if r["query_controllo"] else None}
    return out


def derivazione(p):
    """Errori dovuti alla media dei rapporti e alla somma di valori arrotondati."""
    out = {"media_dei_rapporti": [], "somma_di_arrotondati": []}
    for d in p["domande"]:
        r = d["richiesta"]
        if d["categoria"] == "F":
            pagina = p["wiki"][2][r["pagina"]]
            mesi = semantica.mesi_del_periodo(r["selezioni"]["tempo"]["livello"], r["selezioni"]["tempo"]["valore"])
            aree = C.AREE if r["selezioni"]["luogo"]["livello"] == "nazione" else [r["selezioni"]["luogo"]["valore"]]
            celle = [(m, a) for m in mesi for a in aree]
            giusto = (sum(pagina.viste["numero_resi"][c] for c in celle)
                      / sum(pagina.viste["numero_ordini"][c] for c in celle))
            media = sum(pagina.viste["numero_resi"][c] / pagina.viste["numero_ordini"][c] for c in celle) / len(celle)
            # media dei rapporti - rapporto delle somme = -covarianza(tasso, volume) / volume medio:
            # in valore assoluto non supera (dev. std. dei tassi) x (coefficiente di variazione dei volumi)
            vol = [pagina.viste["numero_ordini"][c] for c in celle]
            tas = [pagina.viste["numero_resi"][c] / pagina.viste["numero_ordini"][c] for c in celle]
            mv = sum(vol) / len(vol)
            sv = (sum((v - mv) ** 2 for v in vol) / len(vol)) ** 0.5
            st = (sum((t - media) ** 2 for t in tas) / len(tas)) ** 0.5
            cov = sum((v - mv) * (t - media) for v, t in zip(vol, tas)) / len(vol)
            assert abs((media - giusto) + cov / mv) < 1e-12
            out["media_dei_rapporti"].append({"id": d["id"], "celle": len(celle),
                                              "differenza_punti": abs(media - giusto) * 100,
                                              "dev_std_tassi_punti": st * 100, "cv_volumi": sv / mv,
                                              "limite_punti": st * sv / mv * 100,
                                              "correlazione": cov / (st * sv) if st and sv else 0.0,
                                              "visibile_a_un_decimale": round(media * 100, 1) != round(giusto * 100, 1)})
        if d["categoria"] == "E" and r["misura"] == "fatturato":
            pagina = p["wiki"][1][r["pagina"]]
            dal_testo = verita.valore_dalla_pagina(pagina, r["misura"], r["selezioni"])
            conn_dati = verita.Dati(p["db_t0"]) if "_dati_t0" not in p else p["_dati_t0"]
            p["_dati_t0"] = conn_dati
            vero_t0 = conn_dati.valore("fatturato", r["selezioni"]) / 1000.0
            out["somma_di_arrotondati"].append({"id": d["id"], "dal_testo": round(dal_testo[0], 1),
                                                "esatto": round(vero_t0, 1),
                                                "diverso": abs(round(dal_testo[0], 1) - round(vero_t0, 1)) > 1e-9})
    # relazione tra tasso e volume nelle celle: la media dei rapporti differisce dal rapporto
    # delle somme di una quantita' pari alla covarianza tra tasso e volume divisa per il volume medio
    pagina = p["wiki"][2]["resi-e-rimborsi"]
    celle = sorted(pagina.viste["numero_ordini"])
    volumi = [pagina.viste["numero_ordini"][c] for c in celle]
    tassi = [pagina.viste["numero_resi"][c] / pagina.viste["numero_ordini"][c] for c in celle]
    mv, mt = sum(volumi) / len(volumi), sum(tassi) / len(tassi)
    cov = sum((v - mv) * (t - mt) for v, t in zip(volumi, tassi)) / len(volumi)
    sv = (sum((v - mv) ** 2 for v in volumi) / len(volumi)) ** 0.5
    st = (sum((t - mt) ** 2 for t in tassi) / len(tassi)) ** 0.5
    per_area, per_mese = {}, {}
    for (mese, area), v in zip(celle, volumi):
        per_area[area] = per_area.get(area, 0) + v
        per_mese[mese] = per_mese.get(mese, 0) + v
    out["tasso_e_volume"] = {
        "celle": len(celle), "volume_minimo": min(volumi), "volume_massimo": max(volumi),
        "rapporto_volumi_tra_aree": max(per_area.values()) / min(per_area.values()),
        "rapporto_volumi_tra_mesi": max(per_mese.values()) / min(per_mese.values()),
        "correlazione": cov / (sv * st), "tasso_minimo": min(tassi), "tasso_massimo": max(tassi)}
    m = out["media_dei_rapporti"]
    a = out["somma_di_arrotondati"]
    out["sintesi"] = {
        "rapporti": {"domande": len(m), "visibili_a_un_decimale": sum(x["visibile_a_un_decimale"] for x in m),
                     "differenza_massima_punti": max(x["differenza_punti"] for x in m),
                     "differenza_media_punti": sum(x["differenza_punti"] for x in m) / len(m),
                     "dev_std_tassi_media_punti": sum(x["dev_std_tassi_punti"] for x in m) / len(m),
                     "cv_volumi_medio": sum(x["cv_volumi"] for x in m) / len(m),
                     "limite_massimo_punti": max(x["limite_punti"] for x in m),
                     "limite_medio_punti": sum(x["limite_punti"] for x in m) / len(m),
                     "correlazione_assoluta_media": sum(abs(x["correlazione"]) for x in m) / len(m)},
        "arrotondamento": {"domande": len(a), "inesatte": sum(x["diverso"] for x in a)},
    }
    return out


def semi(n=SEMI_CONFRONTO):
    """Ripete il confronto su altre istanze: stessi parametri, stesse date e stesse domande, semi diversi."""
    nomi = ("router", "wiki_discesa_sempre", "proposta_v1", "proposta_v2", "v2_senza_freschezza",
            "v2_controllo_per_riga")
    metriche = ("risposte_errate", "mancate_discese", "discese_superflue", "risposte_livello_1",
                "query_complete", "query_controllo")
    istanze = []
    for k in range(n):
        seme = C.SEME + 1000 + k
        with tempfile.TemporaryDirectory() as tmp:
            p = esegui.prepara(radice=tmp, seme=seme)
            testi = esegui.testi_per_costi(tmp, p["db_t1"])
            riga = {"seme": seme}
            for nome in nomi:
                righe, _ = configurazioni.esegui(nome, p["domande"], p["wiki"], p["db_t1"], p["dati"],
                                                 C.DATA_DOMANDE, testi)
                r = configurazioni.riepilogo(righe)
                riga[nome] = {m: r[m] for m in metriche}
            cambiate = lint.esegui(p["wiki"][2], os.path.join(tmp, "wiki", "v2"), p["db_t1"])["celle_da_ricompilare"]
            riga["celle_cambiate"] = {m: sum(1 for c in cambiate if c["misura"] == m)
                                      for m in ("fatturato", "numero_resi", "numero_ordini")}
            istanze.append(riga)
    sintesi = {}
    for nome in nomi:
        sintesi[nome] = {}
        for m in metriche:
            v = [x[nome][m] for x in istanze]
            sintesi[nome][m] = {"min": min(v), "media": sum(v) / len(v), "max": max(v)}
    return {"semi": n, "istanze": istanze, "sintesi": sintesi,
            "istanze_con_resi_cambiati": sum(1 for x in istanze if x["celle_cambiate"]["numero_resi"])}


def principale():
    p = esegui.prepara()
    with open(os.path.join(RADICE, "risultati", "riepilogo.json"), encoding="utf-8") as f:
        riepiloghi = json.load(f)["configurazioni"]
    with open(os.path.join(RADICE, "risultati", "dettaglio.csv"), encoding="utf-8", newline="") as f:
        dettaglio = list(csv.DictReader(f))
    risultato = {
        "schema": schema(p),
        "copertura": copertura(p),
        "freschezza": freschezza(),
        "esposizione": esposizione(dettaglio),
        "convenienza": convenienza(riepiloghi),
        "derivazione": derivazione(p),
        "semi": semi(),
    }
    with open(os.path.join(RADICE, "risultati", "sensibilita.json"), "w", encoding="utf-8") as f:
        json.dump(risultato, f, ensure_ascii=False, indent=2)
    return risultato


if __name__ == "__main__":
    r = principale()
    for punto in r["schema"]["punti"]:
        print("SCHEMA", {k: round(v, 1) for k, v in punto.items()})
    print("PAREGGIO", r["schema"]["pareggio_colonne"])
    for x in r["copertura"]:
        print("COPERTURA", x["mesi"], x["proposta_v2"], x["proposta_v1"])
    f = r["freschezza"]
    print("FRESCHEZZA giorni", json.dumps(f["celle_superate_per_giorni"]))
    print("quota semi", f["quota_semi_con_almeno_una_cella_a_20_giorni"])
    for m, v in f["probabilita_per_mese_a_20_giorni"].items():
        print(m, [(x["eta_mesi"], round(x["probabilita"], 3)) for x in v])
    print("ESPOSIZIONE", json.dumps(r["esposizione"]))
    print("CONVENIENZA", json.dumps(r["convenienza"]))
    print("DERIVAZIONE", json.dumps(r["derivazione"]["sintesi"]))
    print("TASSO E VOLUME", json.dumps(r["derivazione"]["tasso_e_volume"]))
    print("SEMI", r["semi"]["semi"], "con resi cambiati:", r["semi"]["istanze_con_resi_cambiati"])
    for nome, v in r["semi"]["sintesi"].items():
        print("  %-24s" % nome, {m: (x["min"], round(x["media"], 1), x["max"]) for m, x in v.items()})

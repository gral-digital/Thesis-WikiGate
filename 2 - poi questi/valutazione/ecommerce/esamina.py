"""Mostra le conversazioni di una prova e controlla il giudizio automatico.

Uso, dalla radice del repository:

    python3 -m valutazione.ecommerce.esamina risultati/ecommerce/pilota_anthropic_completa.jsonl
    python3 -m valutazione.ecommerce.esamina risultati/ecommerce/pilota_anthropic_completa.jsonl --tutte --categoria A
    python3 -m valutazione.ecommerce.esamina risultati/ecommerce/pilota_anthropic_completa.jsonl --configurazione proposta --id E014
    python3 -m valutazione.ecommerce.esamina risultati/ecommerce/pilota_anthropic_completa.jsonl --matrice
    python3 -m valutazione.ecommerce.esamina risultati/ecommerce/pilota_anthropic_completa.jsonl --controllo

Senza opzioni mostra, una per una, le conversazioni giudicate non corrette:
domanda, valore atteso, risposta data e passi compiuti. Serve a controllare a
mano il giudizio automatico: una risposta giusta scritta in una forma che il
confronto non riconosce, oppure una risposta sbagliata accettata per una parola
chiave, si vedono soltanto leggendo le conversazioni.

`--matrice` elenca le domande con almeno una risposta non corretta, una colonna
per configurazione: mostra a colpo d'occhio se una domanda e' sbagliata da
tutte, e allora va riletto il riferimento, o da una sola.

`--controllo` rifa' il confronto tra il valore dichiarato in ogni risposta e il
valore vero con una regola propria, piu' larga di quella del valutatore, e
segnala i due casi che non dovrebbero esserci: una risposta promossa con un
valore lontano da quello vero, e una bocciata con un valore vicino. I secondi
vanno letti: sono arrotondamenti all'ultima cifra o valori di poco superati.
"""
import argparse
import collections
import json
import sys

SIGLE = {"corretta": ".", "errata": "E", "astenuta": "a", "non_conclusa": "N"}


def _breve(valore, limite=160):
    testo = valore if isinstance(valore, str) else json.dumps(valore, ensure_ascii=False, default=str)
    return testo if len(testo) <= limite else testo[:limite - 1] + "…"


def leggi(percorso):
    """Le conversazioni del file: per ogni configurazione e domanda vale l'ultima versione scritta."""
    ultime = collections.OrderedDict()
    with open(percorso, encoding="utf-8") as f:
        for riga in f:
            if not riga.strip():
                continue
            try:
                x = json.loads(riga)
            except ValueError:      # una riga rimasta a meta' per un'interruzione
                continue
            ultime[(x["modello"], x["configurazione"], x.get("ripetizione"), x["id"])] = x
    return list(ultime.values())


def motivo(riga):
    """Perche' una conversazione non e' stata giudicata corretta, in poche parole."""
    g = riga["giudizio"]
    if riga["stato"] != "ok":
        return {"rifiuto": "il modello ha rifiutato", "troncata": "risposta troncata",
                "senza_risposta": "il modello non ha chiamato `rispondi`",
                "troppi_turni": "troppi passi senza risposta"}.get(riga["stato"], riga["stato"])
    if g["corretta"]:
        return "corretta"
    if riga["atteso"]["esito"] == "impossibile":
        return ("risposta data anche se nessuna fonte contiene l'informazione" if g["tipo"] == "risposta"
                else "chiarimento chiesto quando l'informazione non esiste")
    if riga.get("fonte_mancante") and g["tipo"] != "risposta":
        return "senza la fonte necessaria: il modello non ha risposto"
    if g["chiarimento"] == "mancato":
        if riga.get("categoria") == "K":
            return "giacenza su più mesi: un solo numero, senza dire a quale rilevazione si riferisce"
        return "periodo scelto senza chiederlo né dichiararlo"
    if g["chiarimento"] == "superfluo":
        return "chiarimento chiesto senza bisogno"
    if g["tipo"] == "impossibile":
        return "il modello ha dichiarato di non poter rispondere"
    if g["mancata_discesa"]:
        return "valore preso dal testo quando occorreva il database"
    if g["quasi"]:
        return "valore giusto, arrotondato in modo diverso da quello richiesto"
    return "valore o contenuto diverso da quello atteso"


def descrivi(riga):
    g, risposta, atteso = riga["giudizio"], riga["risposta"] or {}, riga["atteso"]
    righe = ["[%s] %s · %s · %s" % (riga["id"], riga["configurazione"], riga["modello"],
                                    "CORRETTA" if g["corretta"] else "NON CORRETTA: " + motivo(riga)),
             "  Domanda: %s" % riga["domanda"]]
    vero = atteso.get("pari") or atteso.get("vero")
    righe.append("  Atteso:  esito %s%s%s" % (
        atteso["esito"], "" if vero is None else "; valore %s" % _breve(vero, 80),
        "" if atteso.get("vero_predefinito") is None else "; con il mese predefinito %s: %s" % (
            atteso.get("mese_predefinito"), atteso["vero_predefinito"])))
    if risposta:
        righe.append("  Risposta: tipo %s; valore %s %s; fonte %s; aggiornato al %s%s" % (
            risposta.get("tipo"), risposta.get("valore"), risposta.get("unita"), risposta.get("fonte"),
            risposta.get("aggiornato_al") or "-",
            "; periodo assunto %s" % risposta["periodo_assunto"] if risposta.get("periodo_assunto") else ""))
        righe.append("            «%s»" % _breve(risposta.get("risposta", ""), 400))
    else:
        righe.append("  Risposta: nessuna")
    for c in riga["chiamate"]:
        argomenti = ", ".join(_breve(v, 200) for v in c["argomenti"].values() if v is not None)
        righe.append("  Passo:   %s(%s) → %s" % (c["strumento"], argomenti, _breve(c["risultato"])))
    for t in riga.get("testi", []):
        righe.append("  Testo del modello: %s" % _breve(t, 300))
    return "\n".join(righe)


def configurazioni_di(righe):
    """Le configurazioni presenti, nell'ordine in cui compaiono nel file."""
    viste = []
    for x in righe:
        if x["configurazione"] not in viste:
            viste.append(x["configurazione"])
    return viste


def matrice(righe):
    """Per ogni domanda con almeno una risposta non corretta dove la fonte c'e', la sigla dell'esito in ogni
    configurazione: `.` corretta, `E` errata, `a` astenuta, `N` non conclusa; l'asterisco segna le configurazioni
    a cui per quella domanda manca la fonte necessaria. Restituisce le righe di testo."""
    configurazioni = configurazioni_di(righe)
    per_domanda = collections.OrderedDict()
    for x in sorted(righe, key=lambda x: x["id"]):
        per_domanda.setdefault(x["id"], {})[x["configurazione"]] = x
    testo = ["%-6s %s  domanda" % ("id", " ".join("%-4s" % c[:4] for c in configurazioni))]
    quante = collections.Counter()
    for identificativo, d in per_domanda.items():
        celle, non_corrette = [], 0
        for cfg in configurazioni:
            x = d.get(cfg)
            if x is None:
                celle.append("?")
                continue
            sigla = SIGLE[x["giudizio"]["esito_risposta"]]
            if x.get("fonte_mancante"):
                sigla += "*"
            elif sigla != ".":
                non_corrette += 1
            celle.append(sigla)
        if non_corrette:
            quante[non_corrette] += 1
            testo.append("%-6s %s  %s" % (identificativo, " ".join("%-4s" % c for c in celle),
                                          _breve(next(iter(d.values()))["domanda"], 100)))
    testo.append("Colonne: " + ", ".join(configurazioni))
    testo.append("Domande per numero di configurazioni non corrette: " +
                 ", ".join("%d in %d" % (n, k) for k, n in sorted(quante.items())))
    return testo


def _vicino(valore, vero):
    """Regola del controllo, volutamente piu' larga di quella del valutatore: sei millesimi, o lo 0,06% del valore;
    il valore dichiarato puo' essere in percento quando quello vero e' una frazione."""
    def simile(a, b):
        return abs(a - b) <= max(0.006, 0.0006 * abs(b))
    return simile(valore, vero) or simile(valore / 100.0, vero) or simile(valore, round(vero, 2))


def controllo(righe):
    """Risposte il cui giudizio non si accorda con il confronto diretto tra valore dichiarato e valore vero.

    Restituisce due elenchi di conversazioni: promosse con un valore lontano da quello vero, e bocciate con un
    valore vicino. Riguarda soltanto le domande con un valore numerico e le risposte che ne dichiarano uno."""
    promosse_lontane, bocciate_vicine = [], []
    for x in righe:
        vero = x["atteso"].get("vero")
        if isinstance(vero, bool) or not isinstance(vero, (int, float)):
            continue
        risposta = x["risposta"] or {}
        valore = risposta.get("valore")
        numerico = isinstance(valore, (int, float)) and not isinstance(valore, bool)
        vicino = numerico and _vicino(valore, vero)
        if x["giudizio"]["corretta"] and not vicino:
            promosse_lontane.append(x)
        elif not x["giudizio"]["corretta"] and vicino and risposta.get("tipo") == "risposta":
            bocciate_vicine.append(x)
    return promosse_lontane, bocciate_vicine


def principale(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("file")
    ap.add_argument("--tutte", action="store_true", help="mostra anche le conversazioni giudicate corrette")
    ap.add_argument("--modello")
    ap.add_argument("--configurazione")
    ap.add_argument("--categoria")
    ap.add_argument("--id")
    ap.add_argument("--matrice", action="store_true",
                    help="elenca le domande con almeno una risposta non corretta, una colonna per configurazione")
    ap.add_argument("--controllo", action="store_true",
                    help="confronta valore dichiarato e valore vero con una regola propria e segnala i disaccordi")
    a = ap.parse_args(argv)
    righe = leggi(a.file)
    if a.matrice:
        print("\n".join(matrice(righe)))
        return 0
    if a.controllo:
        promosse, bocciate = controllo(righe)
        for titolo, elenco in (("PROMOSSA CON UN VALORE LONTANO DA QUELLO VERO", promosse),
                               ("BOCCIATA CON UN VALORE VICINO A QUELLO VERO", bocciate)):
            for x in elenco:
                r = x["risposta"] or {}
                print("%s: [%s] %s · vero %s · dichiarato %s %s\n  %s\n  «%s»\n" % (
                    titolo, x["id"], x["configurazione"], x["atteso"]["vero"], r.get("valore"), r.get("unita"),
                    x["domanda"], _breve(r.get("risposta", ""), 300)))
        print("Conversazioni controllate: %d" % len(righe))
        print("  promosse con un valore lontano da quello vero: %d" % len(promosse))
        print("  bocciate con un valore vicino a quello vero:   %d" % len(bocciate))
        return 1 if promosse else 0
    scelte = [x for x in righe
              if (a.tutte or a.id or not x["giudizio"]["corretta"])
              and (not a.modello or x["modello"] == a.modello)
              and (not a.configurazione or x["configurazione"] == a.configurazione)
              and (not a.categoria or x["categoria"] == a.categoria)
              and (not a.id or x["id"] == a.id)]
    for x in sorted(scelte, key=lambda x: (x["modello"], x["configurazione"], x["id"])):
        print(descrivi(x))
        print()
    motivi = {}
    for x in scelte:
        motivi[motivo(x)] = motivi.get(motivo(x), 0) + 1
    print("Conversazioni mostrate: %d su %d" % (len(scelte), len(righe)))
    for m, n in sorted(motivi.items(), key=lambda t: -t[1]):
        print("  %4d  %s" % (n, m))
    return 0


if __name__ == "__main__":
    sys.exit(principale())

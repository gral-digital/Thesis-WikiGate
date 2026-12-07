"""Il testo come vista materializzata: quando una richiesta si ricava dalle viste del testo.

Una richiesta e' la coppia (misura, selezioni), dove le selezioni indicano per
ogni dimensione un livello e un valore, ad esempio tempo = (trimestre, 2026-T3)
e luogo = (area, Veneto). `piano_derivazione` stabilisce se il valore richiesto
si ricava dalle viste dichiarate nella pagina e, in caso affermativo, da quali
celle e con quale combinazione.

Regole (paragrafo 7.6 della tesi):
- per ogni dimensione il livello richiesto deve essere uguale a quello della
  vista o piu' aggregato, e le celle necessarie devono essere tutte presenti;
- un flusso si somma lungo tutte le dimensioni;
- uno stock si somma lungo le dimensioni non temporali, non lungo il tempo;
- un rapporto non si somma: si ricava dividendo la somma del numeratore per la
  somma del denominatore, se entrambi sono derivabili.

Limiti dell'implementazione: le viste hanno il mese come livello temporale e un
solo livello per il luogo; un livello piu' aggregato del luogo e' gestito
soltanto se e' il massimo della gerarchia, cioe' la somma di tutti i membri.
Una vista puo' essere riportata direttamente al livello massimo del luogo: ha
allora una sola colonna, con l'etichetta `semantica.ETICHETTA_TOTALE`.
"""
from . import semantica


class Piano:
    """Celle da leggere e modo di combinarle."""

    def __init__(self, combinazione, componenti, unita=None, decimali=None):
        self.combinazione = combinazione      # "somma", "rapporto", "media_rapporti", "lettura"
        self.componenti = componenti          # [(misura della vista, [(mese, membro del luogo), ...]), ...]
        self.unita = unita
        self.decimali = decimali

    def celle(self):
        return [(m, c) for m, celle in self.componenti for c in celle]


def vista_di(contratto, misura):
    for v in contratto["viste"]:
        if v["misura"] == misura:
            return v
    return None


def _celle(schema, contratto, pagina, misura, selezioni, tipo):
    """Celle della vista di una misura che compongono la richiesta, oppure (None, motivo)."""
    vista = vista_di(contratto, misura)
    if vista is None:
        return None, "misura non riportata nel testo"
    if vista["livelli"]["tempo"] != "mese":
        return None, "vista non mensile: non gestita"
    for dim in schema.gerarchie:
        if schema.piu_fine(dim, selezioni[dim]["livello"], vista["livelli"][dim]):
            return None, "dettaglio piu' fine di quello del testo"
    mesi = semantica.mesi_del_periodo(selezioni["tempo"]["livello"], selezioni["tempo"]["valore"])
    if any(m < vista["dal"] or m > vista["al"] for m in mesi):
        return None, "periodo non coperto dal testo"
    if tipo == "stock" and len(mesi) > 1:
        return None, "misura di stock: non sommabile lungo il tempo"
    membri = sorted({c[1] for c in pagina.viste[misura]})
    luogo = selezioni["luogo"]
    if luogo["livello"] == schema.massimo["luogo"]:
        # gerarchia completa e senza sovrapposizioni: il totale e' la somma dei membri; se la vista e' gia'
        # al livello massimo ha una sola colonna, quella del totale
        scelti = membri
    elif luogo["livello"] == vista["livelli"]["luogo"]:
        if luogo.get("valore") not in membri:
            return None, "luogo non riportato nel testo"
        scelti = [luogo["valore"]]
    else:
        return None, "livello del luogo non gestito"
    for dim in schema.gerarchie:
        if dim not in ("tempo", "luogo") and vista["livelli"][dim] != schema.massimo[dim]:
            return None, "vista con dettaglio di %s: non gestita" % dim
    return [(m, a) for m in mesi for a in scelti], None


def piano_derivazione(schema, contratto, pagina, richiesta, tipi="tipizzato"):
    """Restituisce (Piano, None) se la richiesta si ricava dal testo, altrimenti (None, motivo).

    `tipi` seleziona la regola di sommabilita':
    - "tipizzato": flusso, stock e rapporto, come nella proposta;
    - "ingenuo": nessun controllo sul tipo; un rapporto a un livello piu' aggregato
      viene calcolato come media dei rapporti delle celle (errore che la proposta evita).
    Il contratto della versione 1 dichiara i rapporti senza componenti: sono
    leggibili soltanto al livello a cui sono scritti.
    """
    nome, selezioni = richiesta["misura"], richiesta["selezioni"]
    misura = contratto["misure"].get(nome)
    if misura is None:
        return None, "misura non dichiarata nel contratto"
    if misura["tipo"] in ("flusso", "stock"):
        celle, motivo = _celle(schema, contratto, pagina, nome, selezioni, misura["tipo"])
        if celle is None:
            return None, motivo
        vista = vista_di(contratto, nome)
        return Piano("somma" if len(celle) > 1 else "lettura", [(nome, celle)],
                     vista["unita"], vista["decimali"]), None
    # rapporto
    if misura.get("numeratore") is None:
        vista = vista_di(contratto, nome)
        if vista is None:
            return None, "misura non riportata nel testo"
        if any(selezioni[d]["livello"] != vista["livelli"][d] for d in schema.gerarchie):
            return None, "misura non sommabile: i livelli devono coincidere"
        celle, motivo = _celle(schema, contratto, pagina, nome, selezioni, "flusso")
        if celle is None:
            return None, motivo
        return Piano("lettura", [(nome, celle)], vista["unita"], vista["decimali"]), None
    num, motivo = _celle(schema, contratto, pagina, misura["numeratore"], selezioni, "flusso")
    if num is None:
        return None, motivo
    den, motivo = _celle(schema, contratto, pagina, misura["denominatore"], selezioni, "flusso")
    if den is None:
        return None, motivo
    combinazione = "media_rapporti" if (tipi == "ingenuo" and len(num) > 1) else "rapporto"
    return Piano(combinazione, [(misura["numeratore"], num), (misura["denominatore"], den)]), None


def valore_dal_testo(pagina, piano):
    """Calcola il valore dalle celle delle tabelle della pagina, secondo il piano."""
    def cella(misura, chiave):
        return pagina.viste[misura][chiave]

    if piano.combinazione in ("lettura", "somma"):
        misura, celle = piano.componenti[0]
        valori = [cella(misura, c) for c in celle]
        totale = sum(valori)
        # gli importi sono riportati con due decimali: la somma si arrotonda alla stessa precisione
        return round(totale, 2) if any(isinstance(v, float) for v in valori) else totale
    (mn, cn), (md, cd) = piano.componenti
    if piano.combinazione == "rapporto":
        den = sum(cella(md, c) for c in cd)
        return sum(cella(mn, c) for c in cn) / den if den else None
    # media dei rapporti delle singole celle (derivazione ingenua)
    rapporti = [cella(mn, c) / cella(md, c) for c in cn if cella(md, c)]
    return sum(rapporti) / len(rapporti) if rapporti else None

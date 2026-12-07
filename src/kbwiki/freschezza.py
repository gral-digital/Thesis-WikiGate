"""Controllo di freschezza delle viste del testo.

Una cella di una vista e' superata se, dopo la compilazione, i dati da cui
dipende sono cambiati. Il modulo offre due criteri e due modalita'.

Criteri:
- "dipendenza": guarda soltanto cio' che influenza la misura, cioe' le righe
  inserite nella tabella dei fatti e le modifiche alle colonne dichiarate in
  `dipende_da`, lette dal registro delle modifiche;
- "riga": guarda la data piu' recente delle righe di tutte le tabelle del
  contratto. E' prudente ma produce falsi allarmi: la rettifica di un importo
  fa risultare superato anche il numero di resi.

Le dipendenze sono di due specie. Quelle dalle tabelle del contratto (i fatti)
riguardano singole celle. Quelle dalle tabelle delle dimensioni, come
`punti_vendita.area_id`, riguardano la gerarchia: una loro modifica cambia
l'attribuzione di tutte le righe collegate, anche nei periodi consolidati, e
rende quindi superata l'intera vista finche' la pagina non viene ricompilata.

Quando un criterio non e' applicabile si ricade su quello piu' prudente: senza
registro delle modifiche il criterio per dipendenza diventa il criterio per
riga, e le modifiche alle dimensioni non sono rilevabili; se una tabella non ha
ne' una data di modifica ne' una data di inserimento la verifica non e'
possibile, e tutte le celle non consolidate sono trattate come superate.

Modalita':
- per domanda: una query di controllo, limitata al periodo e al luogo richiesti,
  per ciascuna misura componente, preceduta da una lettura del registro delle
  modifiche se la misura dipende da tabelle delle dimensioni;
- per caricamento: una query raggruppata per mese e luogo, il cui risultato vale
  fino al caricamento successivo e viene riusato da tutte le domande. Richiede
  che lo schema della wiki dichiari il registro dei caricamenti e che
  l'aggiornamento dei dati non sia continuo.

Ipotesi e limiti:
- il confronto usa le date di registrazione: la data di compilazione della vista
  deve essere quella dell'ultimo caricamento su cui e' stata calcolata, e ogni
  caricamento deve contenere tutte le registrazioni fino alla propria data;
- il registro delle modifiche deve avere le colonne tabella, riga_id, colonna e
  registrato_il, e le tabelle una chiave `id`;
- una modifica che sposta una riga dei fatti da una cella a un'altra (cambio
  della data o del luogo) viene attribuita alla sola cella di arrivo;
- le cancellazioni fisiche non sono rilevate.
"""
from datetime import date, timedelta

from . import semantica, viste


def _join(da, clausole):
    return " ".join(["FROM %s" % da] + ["JOIN " + j for j in clausole])


def rami(schema, contratto, misura_nome, criterio):
    """Restituisce (locali, globali), oppure None se la verifica delle celle non e' possibile.

    locali: elenco di (FROM ... JOIN ..., colonna data, condizione, colonna tempo), riferiti alle celle;
    globali: condizioni sul registro delle modifiche che individuano le modifiche alle tabelle delle
             dimensioni da cui la misura dipende.
    """
    vista = viste.vista_di(contratto, misura_nome)
    liv_luogo = vista["livelli"]["luogo"]
    reg = contratto["registro_modifiche"]
    m = contratto["misure_sql"][misura_nome]
    per_tabella = {}
    for dip in m.get("dipende_da", []):
        tab, nome = dip.split(".")
        per_tabella.setdefault(tab, []).append(nome)

    def condizione(tab, colonne):
        return "%s.tabella = '%s' AND %s.colonna IN (%s)" % (reg, tab, reg, ", ".join("'%s'" % c for c in colonne))

    globali = [condizione(tab, colonne) for tab, colonne in sorted(per_tabella.items())
               if reg and tab not in contratto["tabelle"]]
    if criterio == "dipendenza" and not reg:
        criterio = "riga"  # modifiche non tracciate per colonna
    locali = []
    if criterio == "riga":
        for tab, d in contratto["tabelle"].items():
            col = d["modifica"] or d["inserimento"]
            if not col:
                return None
            locali.append((_join(tab, schema.percorso_al_livello(tab, liv_luogo)), col, None, d["tempo"]))
        return locali, globali
    fatti = m["tabella"]
    col = contratto["tabelle"][fatti]["inserimento"] or contratto["tabelle"][fatti]["modifica"]
    if not col:
        return None
    verso_luogo = schema.percorso_al_livello(fatti, liv_luogo)
    locali.append((_join(fatti, verso_luogo), col, None, m["tempo"]))
    for tab, colonne in sorted(per_tabella.items()):
        if tab not in contratto["tabelle"]:
            continue
        clausole = ["%s ON %s.id = %s.riga_id" % (tab, tab, reg)]
        clausole += schema.percorso(tab, fatti, anche_inverso=True)
        unite = {reg} | {c.split(" ON ")[0] for c in clausole}
        clausole += [j for j in verso_luogo if j.split(" ON ")[0] not in unite]
        locali.append((_join(reg, clausole), "%s.registrato_il" % reg, condizione(tab, colonne), m["tempo"]))
    return locali, globali


def sql_controllo(schema, contratto, misura_nome, criterio, dal, al, membro=None, raggruppato=False):
    """Query di controllo: ultima modifica rilevante nel periodo [dal, al] (date ISO). None se non verificabile.

    La forma raggruppata restituisce una riga per cella (mese, luogo) e, se la
    misura dipende da tabelle delle dimensioni, una riga con mese e luogo nulli
    che riporta l'ultima modifica a quelle tabelle.
    """
    r = rami(schema, contratto, misura_nome, criterio)
    if r is None:
        return None
    locali, globali = r
    vista = viste.vista_di(contratto, misura_nome)
    col_luogo = schema.colonna_luogo(vista["livelli"]["luogo"])
    reg = contratto["registro_modifiche"]
    parti, parametri = [], []
    for da, col, cond, tempo in locali:
        dove = ["%s BETWEEN ? AND ?" % tempo]
        parametri += [dal, al]
        if cond:
            dove.append(cond)
        if membro and not raggruppato:
            dove.append("%s = ?" % col_luogo)
            parametri.append(membro)
        if raggruppato:
            parti.append("SELECT strftime('%%Y-%%m', %s) AS mese, %s AS luogo, MAX(%s) AS ultima %s WHERE %s "
                         "GROUP BY 1, 2" % (tempo, col_luogo, col, da, " AND ".join(dove)))
        else:
            parti.append("SELECT MAX(%s) AS ultima %s WHERE %s" % (col, da, " AND ".join(dove)))
    if raggruppato:
        for cond in globali:
            parti.append("SELECT NULL AS mese, NULL AS luogo, MAX(%s.registrato_il) AS ultima FROM %s WHERE %s"
                         % (reg, reg, cond))
        return "SELECT mese, luogo, MAX(ultima) FROM (%s) GROUP BY 1, 2" % " UNION ALL ".join(parti), parametri
    return "SELECT MAX(ultima) FROM (%s)" % " UNION ALL ".join(parti), parametri


def sql_dimensioni(schema, contratto, misura_nome, criterio):
    """Ultima modifica alle tabelle delle dimensioni da cui la misura dipende. None se non ce ne sono."""
    r = rami(schema, contratto, misura_nome, criterio)
    if r is None or not r[1]:
        return None
    reg = contratto["registro_modifiche"]
    return "SELECT MAX(%s.registrato_il) FROM %s WHERE %s" % (reg, reg, " OR ".join("(%s)" % c for c in r[1]))


def consolidata(mese, compilata_il, giorni):
    """Vero se il mese era gia' consolidato quando la vista e' stata compilata."""
    if giorni is None:
        return False
    fine = semantica.intervallo("mese", mese)[1]
    return fine + timedelta(days=giorni) <= date.fromisoformat(compilata_il)


class Controllore:
    """Esegue i controlli di freschezza e conserva i risultati dei controlli raggruppati."""

    def __init__(self, esecutore, schema, criterio="dipendenza", per_caricamento=True, consolidamento=True):
        self.esecutore = esecutore
        self.schema = schema
        self.criterio = criterio
        self.per_caricamento = per_caricamento
        self.consolidamento = consolidamento
        self._cache = {}
        self._caricamento = None
        self._letto = False
        self.motivo = None  # motivo dell'ultimo esito negativo di `celle_superate`

    def nuova_domanda(self):
        """Da chiamare all'inizio di ogni domanda: l'ultimo caricamento viene riletto."""
        self._letto = False

    def ultimo_caricamento(self):
        """(identificativo, data) dell'ultimo caricamento, letto una volta per domanda; None se non dichiarato."""
        reg = self.schema.caricamenti
        if not reg:
            return None
        if not self._letto:
            riga = self.esecutore.esegui(
                "SELECT %s, %s FROM %s ORDER BY %s DESC LIMIT 1"
                % (reg["identificativo"], reg["data"], reg["tabella"], reg["identificativo"]), tipo="metadati")
            self._caricamento = tuple(riga[0]) if riga else None
            self._letto = True
        return self._caricamento

    def celle_superate(self, pagina_nome, contratto, misura_vista, celle, membri_pagina=None):
        """Sottoinsieme di `celle` (mese, luogo) da considerare superate.

        `membri_pagina` sono i membri del luogo riportati nella pagina: servono a
        riconoscere, quando la richiesta li somma tutti, le righe attribuite a un
        membro comparso dopo la compilazione.
        """
        vista = viste.vista_di(contratto, misura_vista)
        tc = vista["compilata_il"]
        giorni = contratto["consolidamento_giorni"] if self.consolidamento else None
        da_verificare = [c for c in celle if not consolidata(c[0], tc, giorni)]
        dimensioni = sql_dimensioni(self.schema, contratto, misura_vista, self.criterio)
        self.motivo = "dati modificati dopo la compilazione"
        if not da_verificare and dimensioni is None:
            return set()
        caricamento = None
        if self.per_caricamento and contratto.get("aggiornamento") != "continuo":
            caricamento = self.ultimo_caricamento()
        if caricamento is not None:
            chiave = (pagina_nome, misura_vista, caricamento[0])
            if chiave not in self._cache:
                d0 = semantica.intervallo("mese", vista["dal"])[0].isoformat()
                d1 = semantica.intervallo("mese", vista["al"])[1].isoformat()
                q = sql_controllo(self.schema, contratto, misura_vista, self.criterio, d0, d1, raggruppato=True)
                if q is None:
                    self.motivo = "freschezza non verificabile"
                    return set(da_verificare)
                self._cache[chiave] = {(m, a): u for m, a, u in
                                       self.esecutore.esegui(q[0], q[1], tipo="controllo")}
            ultime = self._cache[chiave]
            if (ultime.get((None, None)) or "") > tc:
                self.motivo = "gerarchia modificata dopo la compilazione"
                return set(celle)  # l'intera vista e' superata, anche nei periodi consolidati
            superate = {c for c in da_verificare if (ultime.get(c) or "") > tc}
            if membri_pagina:
                richiesti = {}
                for mese, membro in da_verificare:
                    richiesti.setdefault(mese, set()).add(membro)
                for (mese, membro), ultima in ultime.items():
                    if (mese in richiesti and membro not in membri_pagina and (ultima or "") > tc
                            and richiesti[mese] >= set(membri_pagina)):
                        superate |= {(mese, a) for a in richiesti[mese]}
            return superate
        # per domanda
        if dimensioni is not None:
            ultima = self.esecutore.esegui(dimensioni, (), tipo="metadati")[0][0]
            if (ultima or "") > tc:
                self.motivo = "gerarchia modificata dopo la compilazione"
                return set(celle)
        if not da_verificare:
            return set()
        mesi = sorted({c[0] for c in da_verificare})
        d0 = semantica.intervallo("mese", mesi[0])[0].isoformat()
        d1 = semantica.intervallo("mese", mesi[-1])[1].isoformat()
        membri = {c[1] for c in da_verificare}
        membro = next(iter(membri)) if len(membri) == 1 else None
        q = sql_controllo(self.schema, contratto, misura_vista, self.criterio, d0, d1, membro=membro)
        if q is None:
            self.motivo = "freschezza non verificabile"
            return set(da_verificare)
        ultima = self.esecutore.esegui(q[0], q[1], tipo="controllo")[0][0]
        return set(da_verificare) if (ultima or "") > tc else set()

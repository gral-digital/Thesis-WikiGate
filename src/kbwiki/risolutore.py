"""Procedura di decisione: dal testo, dai dati o con una richiesta di chiarimento.

Il risolutore riceve l'interpretazione della domanda (la richiesta) e la pagina
pertinente, ed esegue in modo deterministico i controlli del capitolo 7:

1. intento: le domande concettuali trovano risposta nella prosa;
2. parametri: se manca un parametro richiesto usa il valore predefinito
   dichiarato dal contratto, dichiarandolo nella risposta, oppure chiede;
3. compatibilita': verifica che il valore si ricavi dalle viste del testo;
4. freschezza: verifica che le celle usate non siano superate.

Se i controlli 3 e 4 danno esito positivo la risposta viene dal testo (livello
di affidabilita' 1). Altrimenti il risolutore scende nei dati con una query
generata dalle definizioni del contratto (livello 2). Le richieste che non si
esprimono come (misura, selezioni), per esempio elenchi o filtri su attributi
non dichiarati, richiedono una query scritta dal modello (livello 3).

Ogni risposta dichiara la fonte e la data a cui il valore e' aggiornato: la data
di compilazione della vista per le risposte dal testo, la data dell'ultimo
caricamento del database per le risposte dai dati (la data odierna se lo schema
della wiki non dichiara un registro dei caricamenti).
"""
import json
from datetime import date, timedelta

from . import contratto as mod_contratto
from . import freschezza, semantica, viste



class Opzioni:
    """Varianti della procedura usate nel confronto sperimentale."""

    def __init__(self, tipi="tipizzato", freschezza="dipendenza", per_caricamento=True,
                 consolidamento=True, predefiniti=True, controllo_parametri=True,
                 risposta_dal_testo=True, sql_generato=True, data_caricamento=True):
        self.tipi = tipi                                # "tipizzato" oppure "ingenuo"
        self.freschezza = freschezza                    # None, "riga", "dipendenza" oppure "eta"
        self.per_caricamento = per_caricamento          # controllo raggruppato e riusato
        self.consolidamento = consolidamento            # salta i periodi consolidati
        self.predefiniti = predefiniti                  # usa i valori predefiniti dichiarati
        self.controllo_parametri = controllo_parametri  # False: sceglie un valore senza dichiararlo
        self.risposta_dal_testo = risposta_dal_testo    # False: scende sempre per i dati
        self.sql_generato = sql_generato                # False: la query e' scritta dal modello
        self.data_caricamento = data_caricamento        # False: le risposte dai dati riportano la data odierna


def ultimo_mese_chiuso(oggi):
    primo = oggi.replace(day=1)
    return (primo - timedelta(days=1)).strftime("%Y-%m")


class Risolutore:
    def __init__(self, pagine, esecutore, opzioni=None, oggi=None, registro=None):
        self.pagine = pagine
        self.schema = semantica.Schema(pagine["schema"].frontmatter)
        self.esecutore = esecutore
        self.opzioni = opzioni or Opzioni()
        self.oggi = oggi or date.today()
        self.registro = registro  # percorso di un file JSON Lines, facoltativo
        self._contratti = {}
        criterio = self.opzioni.freschezza if self.opzioni.freschezza in ("riga", "dipendenza") else "dipendenza"
        self.controllore = freschezza.Controllore(
            esecutore, self.schema, criterio=criterio,
            per_caricamento=self.opzioni.per_caricamento, consolidamento=self.opzioni.consolidamento)

    def contratto(self, nome_pagina):
        if nome_pagina not in self._contratti:
            self._contratti[nome_pagina] = mod_contratto.normalizza(
                self.pagine[nome_pagina].frontmatter, self.schema)
        return self._contratti[nome_pagina]

    def registra(self, voce):
        if self.registro:
            with open(self.registro, "a", encoding="utf-8") as f:
                f.write(json.dumps(voce, ensure_ascii=False, default=str) + "\n")

    # ------------------------------------------------------------------
    def risolvi(self, richiesta):
        self.controllore.nuova_domanda()
        esito = self._risolvi(richiesta)
        self.registra({"richiesta": richiesta, "esito": {k: v for k, v in esito.items() if k != "traccia"}})
        return esito

    def _predefinito(self, nome):
        if nome == "periodo":
            mese = ultimo_mese_chiuso(self.oggi)
            return ({"livello": "mese", "valore": mese},
                    "periodo non indicato: uso l'ultimo mese chiuso (%s)" % semantica.etichetta_periodo("mese", mese))
        return ({"livello": self.schema.massimo[nome]}, "%s non indicato: uso il totale" % nome)

    def _alternative(self, nome, contratto, pagina):
        """Alternative da proporre quando manca un parametro richiesto senza valore predefinito."""
        vista = contratto["viste"][0] if contratto["viste"] else None
        if nome == "periodo":
            return (["un mese tra %s e %s" % (vista["dal"], vista["al"]), "un trimestre", "un altro periodo"]
                    if vista else [])
        membri = sorted({c[1] for c in pagina.viste.get(vista["misura"], {})}) if vista and nome == "luogo" else []
        return membri + ["il totale"]

    def _al_database(self):
        caricamento = self.controllore.ultimo_caricamento() if self.opzioni.data_caricamento else None
        return caricamento[1] if caricamento else self.oggi.isoformat()

    def _risolvi(self, richiesta):
        intento = richiesta["intento"]
        pagina = self.pagine[richiesta["pagina"]]
        base = {"esito": None, "livello": None, "valore": None, "unita": None, "decimali": None,
                "fonte": None, "al": None, "assunzioni": [], "motivo": None, "traccia": []}

        # 1. intento
        if intento == "concetto":
            return dict(base, esito="testo", fonte="testo", motivo="domanda concettuale")
        c = self.contratto(pagina.nome)
        if intento == "fuori_classe":
            par = tuple(richiesta.get("parametri_sql", ()))
            righe = self.esecutore.esegui(richiesta["sql_libero"], par)
            base["traccia"].append(("discesa", richiesta["sql_libero"], righe, 3, par))
            return dict(base, esito="dati", livello=3, valore=righe, fonte="database", al=self._al_database(),
                        motivo="richiesta non esprimibile come misura e livelli")
        misura = c["misure"].get(richiesta["misura"])
        if misura is None:
            return dict(base, esito="errore", motivo="misura non dichiarata nel contratto",
                        alternative=sorted(c["misure"]))

        # 2. parametri richiesti
        selezioni = dict(richiesta["selezioni"] or {})
        dichiarati = {p["nome"]: p for p in c["parametri"]}
        # il periodo, poi le altre dimensioni dello schema: il nome del parametro e' quello della dimensione
        for nome, dim in [("periodo", "tempo")] + [(d, d) for d in self.schema.gerarchie if d != "tempo"]:
            if selezioni.get(dim):
                continue
            p = dichiarati.get(nome)
            if p is None and dim != "tempo":
                selezioni[dim] = {"livello": self.schema.massimo[dim]}  # non richiesto: l'intero
                continue
            valore, nota = self._predefinito(nome)
            if not self.opzioni.controllo_parametri:
                selezioni[dim] = valore                 # sceglie senza dichiararlo
            elif p and p["predefinito"] and self.opzioni.predefiniti:
                selezioni[dim] = valore
                base["assunzioni"].append(nota)
            else:
                return dict(base, esito="chiarimento", motivo="manca il %s" % nome,
                            alternative=self._alternative(nome, c, pagina))
        for dim in self.schema.gerarchie:
            if not selezioni.get(dim):
                selezioni[dim] = {"livello": self.schema.massimo[dim]}
        richiesta_completa = {"misura": richiesta["misura"], "selezioni": selezioni}

        # 3. compatibilita' con le viste del testo
        piano, motivo = (None, "risposta dal testo disattivata")
        if self.opzioni.risposta_dal_testo:
            piano, motivo = viste.piano_derivazione(self.schema, c, pagina, richiesta_completa, self.opzioni.tipi)

        # 4. freschezza delle celle usate
        if piano is not None and self.opzioni.freschezza == "eta":
            # criterio per eta', senza registro delle modifiche: il testo vale soltanto per i mesi che alla
            # compilazione erano gia' consolidati
            for misura_vista, celle in piano.componenti:
                compilata = viste.vista_di(c, misura_vista)["compilata_il"]
                if any(not freschezza.consolidata(mese, compilata, c["consolidamento_giorni"]) for mese, _luogo in celle):
                    piano, motivo = None, "periodo non ancora consolidato alla compilazione"
                    break
        elif piano is not None and self.opzioni.freschezza:
            for misura_vista, celle in piano.componenti:
                prima = self.esecutore.contatori["controllo"]
                membri = {cella[1] for cella in pagina.viste.get(misura_vista, {})}
                superate = self.controllore.celle_superate(pagina.nome, c, misura_vista, celle, membri)
                if self.esecutore.contatori["controllo"] > prima:
                    _tipo, sql, par, righe = self.esecutore.registro[-1]
                    base["traccia"].append(("controllo", sql, righe, par))
                if superate:
                    piano, motivo = None, self.controllore.motivo
                    break

        if piano is not None:
            valore = viste.valore_dal_testo(pagina, piano)
            base["traccia"].append(("lettura_celle", len(piano.celle())))
            compilata = min(viste.vista_di(c, m)["compilata_il"] for m, _ in piano.componenti)
            esito = dict(base, esito="testo", livello=1, valore=valore, unita=piano.unita,
                         decimali=piano.decimali, fonte="testo", al=compilata,
                         motivo="vista compatibile e aggiornata")
        else:
            # Uno stock non si somma nel tempo: la query generata, che somma le righe del periodo,
            # vale soltanto quando il periodo richiesto coincide con la grana temporale dei dati.
            grana = c["grana"]["tempo"]
            if misura["tipo"] == "stock" and selezioni["tempo"]["livello"] != grana:
                return dict(base, esito="chiarimento", alternative=[],
                            motivo="misura di stock: indicare un singolo %s" % grana)
            sql, par = semantica.sql_misura(self.schema, c["misure_sql"], richiesta["misura"], selezioni)
            valore = self.esecutore.esegui(sql, par)[0][0]
            if self.opzioni.sql_generato:
                livello = 2
            else:  # la query e' scritta dal modello: affidabile se ricalca una query verificata
                verificata = (selezioni["tempo"]["livello"] == "mese"
                              and selezioni["luogo"]["livello"] == c["viste"][0]["livelli"]["luogo"]
                              and selezioni["prodotto"]["livello"] == self.schema.massimo["prodotto"])
                livello = 2 if verificata else 3
            base["traccia"].append(("discesa", sql, [(valore,)], livello, tuple(par)))
            esito = dict(base, esito="dati", livello=livello, valore=valore, fonte="database",
                         al=self._al_database(), motivo=motivo)
        if intento == "ibrido" and esito["esito"] == "dati":
            esito["esito"] = "testo_e_dati"
        return esito

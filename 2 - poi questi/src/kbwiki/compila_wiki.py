"""Compilazione delle pagine della wiki a partire dallo stato del database.

Le pagine sono generate da un programma e non da un LLM: i valori delle tabelle
sono il risultato delle query verificate eseguite al momento della compilazione,
e la prosa e' un testo fisso. In un sistema reale la prosa e' scritta dall'LLM
durante l'ingest, mentre le tabelle restano generate dalle query (paragrafo 7.1
della tesi): la valutazione riproduce quindi la parte deterministica del
processo e non misura la qualita' della prosa.

Sono prodotte due varianti:
- versione 2: componenti additive in forma esatta (resi, ordini, fatturato in
  euro), rapporti non memorizzati;
- versione 1: come nella prima stesura della tesi, con il tasso di reso
  memorizzato a una cifra decimale e il fatturato in migliaia di euro.
"""
import os

from . import config as C
from . import pagine, semantica

QUERY_VERIFICATE = {
    "numero_resi_per_mese_e_area.sql": (
        "-- Numero di resi per mese (data del reso) e area del punto vendita\n"
        "SELECT strftime('%Y-%m', resi.data_reso) AS mese, aree.nome AS area, COUNT(*) AS numero_resi\n"
        "FROM resi\n"
        "JOIN ordini ON ordini.id = resi.ordine_id\n"
        "JOIN punti_vendita ON punti_vendita.id = ordini.punto_vendita_id\n"
        "JOIN aree ON aree.id = punti_vendita.area_id\n"
        "WHERE resi.data_reso BETWEEN :dal AND :al\n"
        "GROUP BY mese, area"),
    "numero_ordini_per_mese_e_area.sql": (
        "-- Numero di ordini consegnati per mese (data di consegna) e area\n"
        "SELECT strftime('%Y-%m', ordini.data_consegna) AS mese, aree.nome AS area, COUNT(*) AS numero_ordini\n"
        "FROM ordini\n"
        "JOIN punti_vendita ON punti_vendita.id = ordini.punto_vendita_id\n"
        "JOIN aree ON aree.id = punti_vendita.area_id\n"
        "WHERE ordini.data_consegna BETWEEN :dal AND :al\n"
        "GROUP BY mese, area"),
    "fatturato_per_mese_e_area.sql": (
        "-- Fatturato (somma degli importi degli ordini consegnati) per mese e area\n"
        "SELECT strftime('%Y-%m', ordini.data_consegna) AS mese, aree.nome AS area,\n"
        "       ROUND(SUM(ordini.importo), 2) AS fatturato\n"
        "FROM ordini\n"
        "JOIN punti_vendita ON punti_vendita.id = ordini.punto_vendita_id\n"
        "JOIN aree ON aree.id = punti_vendita.area_id\n"
        "WHERE ordini.data_consegna BETWEEN :dal AND :al\n"
        "GROUP BY mese, area"),
}
MISURA_DI_QUERY = {"numero_resi": "numero_resi_per_mese_e_area.sql",
                   "numero_ordini": "numero_ordini_per_mese_e_area.sql",
                   "fatturato": "fatturato_per_mese_e_area.sql"}


def aree(conn):
    return [r[0] for r in conn.execute("SELECT nome FROM aree ORDER BY id")]


def calcola_vista(conn, misura, dal, al):
    """Esegue la query verificata della misura: {(mese, area): valore}."""
    sql = QUERY_VERIFICATE[MISURA_DI_QUERY[misura]]
    d0 = semantica.intervallo("mese", dal)[0].isoformat()
    d1 = semantica.intervallo("mese", al)[1].isoformat()
    celle = {(m, a): 0 for m in semantica.mesi_tra(dal, al) for a in aree(conn)}
    for mese, area, valore in conn.execute(sql, {"dal": d0, "al": d1}):
        celle[(mese, area)] = valore
    return celle


# --------------------------------------------------------------------- prosa

POLITICA = """# Politica di reso

Questa pagina riassume le regole con cui l'azienda accetta e rimborsa i resi dei clienti. Fonte: procedura operativa PR-07, revisione di marzo 2026.

## Termini

Il cliente può restituire un articolo entro 30 giorni dalla data di consegna. Oltre questo termine il reso è accettato soltanto per i difetti coperti dalla garanzia legale di 24 mesi.

## Condizioni

L'articolo deve essere integro e completo dell'imballo originale. La condizione non si applica quando il motivo del reso è un difetto dell'articolo o un danno subito durante il trasporto. Gli articoli personalizzati su richiesta del cliente non possono essere restituiti per ripensamento.

## Procedura di rimborso

1. Il punto vendita che ha effettuato la consegna ritira l'articolo e registra il reso nel sistema gestionale, indicando la data del reso e il motivo.
2. L'ufficio commerciale verifica che il reso rispetti termini e condizioni.
3. Il rimborso viene disposto entro 14 giorni dalla registrazione, con lo stesso mezzo di pagamento usato per l'ordine.

Le spese di restituzione sono a carico dell'azienda per gli articoli difettosi, non conformi o danneggiati nel trasporto, e a carico del cliente in caso di ripensamento.

## Motivi di reso

Il gestionale prevede quattro motivi: difettoso, non conforme, ripensamento, danneggiato nel trasporto. Il motivo è scelto dall'addetto del punto vendita al momento della registrazione.

## Registrazioni tardive

La data del reso è quella in cui il cliente riconsegna l'articolo. La registrazione nel gestionale può avvenire più tardi, soprattutto per i resi gestiti tramite corriere, e in casi rari anche a distanza di oltre un mese. I conteggi dei mesi recenti possono quindi crescere dopo la chiusura del mese: si veda [[resi-e-rimborsi]].
"""

GLOSSARIO = """# Glossario degli indicatori

Definizioni degli indicatori usati dall'ufficio commerciale. Le pagine con sezione dati rimandano a queste definizioni.

## Ordine consegnato

Ordine per il quale la merce è stata consegnata al cliente. Ogni ordine è attribuito al punto vendita che lo ha consegnato e, attraverso il punto vendita, a un'area.

## Fatturato

Somma degli importi degli ordini consegnati nel periodo. L'importo di un ordine tiene conto degli sconti e delle rettifiche registrate dopo la consegna; i rimborsi dei resi non vengono sottratti. Il fatturato di un periodo più lungo è la somma dei fatturati dei periodi che lo compongono.

## Numero di resi

Numero dei resi la cui data di reso cade nel periodo, indipendentemente dalla data in cui il reso è stato registrato nel gestionale. Un reso è attribuito all'area del punto vendita che ha consegnato l'ordine.

## Tasso di reso

Rapporto tra il numero di resi del periodo e il numero di ordini consegnati nello stesso periodo. Non è una media dei tassi: il tasso di un trimestre o dell'intera nazione si calcola dividendo la somma dei resi per la somma degli ordini, perché mesi e aree hanno volumi di ordini diversi.

## Rettifica

Modifica dell'importo di un ordine registrata dopo la consegna, per esempio per uno sconto riconosciuto in seguito o per la correzione di un errore di prezzo. Le rettifiche vengono registrate fino a circa quattro mesi dopo la consegna.

## Periodo consolidato

Periodo per il quale non sono più attese registrazioni tardive né rettifiche. Per i dati commerciali un mese si considera consolidato 120 giorni dopo la sua chiusura.

## Livelli di dettaglio

Il tempo si articola in giorno, mese, trimestre e anno; il luogo in punto vendita, area e nazione; il prodotto in articolo e categoria.
"""

PROSA_RESI = """# Resi e rimborsi

Andamento dei resi per area. Le regole sono descritte in [[politica-di-reso]], le definizioni degli indicatori in [[glossario-indicatori]].

## Che cosa riporta la pagina

Le tabelle in fondo alla pagina riportano, per ciascun mese e per ciascuna area, %(riporta)s. Per periodi, aree o dettagli diversi da quelli delle tabelle occorre interrogare i dati.

## Andamento e interpretazione

Il tasso di reso è rimasto stabile per la maggior parte del periodo, con differenze contenute tra le aree. I resi seguono gli ordini con circa due settimane di ritardo: dopo il picco di vendite di dicembre i resi aumentano a gennaio, senza che il tasso cambi in modo significativo.

L'elettronica è la categoria con il tasso di reso più alto, soprattutto per il motivo «difettoso»; il dettaglio per categoria non è riportato nelle tabelle.

A settembre 2026 il tasso di reso del Lazio è salito in modo evidente rispetto ai mesi precedenti. La causa è un lotto difettoso di articoli di elettronica consegnato nell'area all'inizio del mese: il fornitore ha riconosciuto il difetto e la sostituzione del lotto è stata concordata nella riunione della direzione commerciale del 14 ottobre 2026. L'aumento non riguarda le altre aree.

## Avvertenze

I resi possono essere registrati in ritardo rispetto alla data in cui sono avvenuti: i valori degli ultimi mesi possono quindi aumentare dopo la compilazione della pagina.
"""

PROSA_VENDITE = """# Andamento vendite per area

Fatturato degli ordini consegnati, per area. La definizione di fatturato si trova in [[glossario-indicatori]].

## Che cosa riporta la pagina

La tabella in fondo alla pagina riporta, per ciascun mese e per ciascuna area, %(riporta)s. Per periodi, aree o dettagli diversi da quelli della tabella occorre interrogare i dati.

## Andamento e interpretazione

La Lombardia è l'area con il fatturato più alto, il Lazio quella con il fatturato più basso; le altre tre aree hanno volumi simili tra loro. L'andamento è stagionale: il fatturato scende ad agosto, quando molti punti vendita riducono l'orario, e raggiunge il massimo a dicembre.

Rispetto all'anno precedente il fatturato cresce in tutte le aree, in linea con l'aumento del numero di ordini; lo scontrino medio è rimasto sostanzialmente invariato.

## Avvertenze

Gli importi possono essere rettificati dopo la consegna, per sconti riconosciuti in seguito o per la correzione di errori di prezzo. Le rettifiche vengono registrate fino a circa quattro mesi dopo la consegna e modificano il fatturato di mesi già chiusi.
"""

SCHEMA_FRONTMATTER = {
    "titolo": "Schema della wiki",
    "tipo": "schema",
    "gerarchie": {
        "tempo": ["giorno", "mese", "trimestre", "anno"],
        "luogo": ["punto_vendita", "area", "nazione"],
        "prodotto": ["articolo", "categoria", "tutti"],
    },
    "livelli": {
        "punto_vendita": "punti_vendita.nome",
        "area": "aree.nome",
        "articolo": "articoli.nome",
        "categoria": "articoli.categoria",
    },
    "relazioni": [
        {"da": "resi.ordine_id", "a": "ordini.id"},
        {"da": "ordini.punto_vendita_id", "a": "punti_vendita.id"},
        {"da": "punti_vendita.area_id", "a": "aree.id"},
        {"da": "ordini.articolo_id", "a": "articoli.id"},
    ],
    "registro_caricamenti": {"tabella": "caricamenti", "identificativo": "id", "data": "eseguito_il"},
}

SCHEMA = """# Schema della wiki

Questo file stabilisce le convenzioni che l'agente segue quando mantiene la wiki e quando risponde alle domande. Le fonti grezze stanno nella cartella `fonti/` e non vengono mai modificate.

## Tipi di pagina

- `pagina_testuale`: concetti, procedure e definizioni.
- `pagina_con_dati`: argomenti che hanno una controparte nel database. Il frontmatter contiene il contratto di discesa; la sezione «Dati di sintesi» contiene le viste del testo.

## Regole per le pagine con dati

1. I valori numerici compaiono soltanto nelle tabelle della sezione «Dati di sintesi». Le tabelle sono prodotte eseguendo le query verificate della cartella `query/` e non vanno mai scritte o corrette a mano.
2. La prosa interpreta i valori e ne spiega le cause, senza riportare numeri che non siano nelle tabelle.
3. Ogni vista del testo dichiara misura, livelli, periodo e data di compilazione.
4. Un rapporto non si memorizza: si dichiarano numeratore e denominatore e lo si ricava dai componenti.

## Gerarchie, livelli e relazioni

Le gerarchie dei livelli, la colonna che identifica i membri di ciascun livello e le relazioni tra le tabelle sono dichiarate nel frontmatter di questo file e valgono per tutti i contratti. Il tempo si articola in giorno, mese, trimestre e anno; il luogo in punto vendita, area e nazione; il prodotto in articolo e categoria.

Ogni punto vendita appartiene a una sola area e ogni articolo a una sola categoria; tutti gli ordini hanno un punto vendita e un articolo. Le gerarchie sono quindi complete e senza sovrapposizioni: il valore di un livello è la somma dei valori dei suoi membri.

## Caricamento dei dati

Il database viene caricato una volta per notte. Ogni caricamento è annotato nella tabella indicata dal campo `registro_caricamenti`.

## Come rispondere alle domande

Per le domande che riguardano una pagina con dati si segue la skill `discesa-nei-dati`.
"""


def _indice(versione, tc):
    return """# Indice della wiki

Aggiornato il %s.

- [[politica-di-reso]] — regole, termini e procedura di rimborso dei resi (pagina testuale)
- [[glossario-indicatori]] — definizioni di fatturato, numero di resi, tasso di reso (pagina testuale)
- [[resi-e-rimborsi]] — andamento dei resi per area, con sezione dati (resi, ordini)
- [[andamento-vendite-per-area]] — fatturato per area, con sezione dati (ordini)
- [[schema]] — convenzioni della wiki
""" % tc


def _registro(tc):
    return """# Registro delle operazioni

## [%s] ingest | Procedura operativa PR-07
Create le pagine politica-di-reso e glossario-indicatori.

## [%s] ingest | Verbale della direzione commerciale del 14 ottobre 2026
Aggiornata la pagina resi-e-rimborsi (causa dell'aumento dei resi nel Lazio).

## [%s] compilazione | Viste del testo
Ricalcolate le tabelle di resi-e-rimborsi e andamento-vendite-per-area con le query verificate.
""" % (tc, tc, tc)


# ------------------------------------------------------------------ contratti

def _contratto_resi_v2(tc):
    periodo = {"dal": C.VISTE_DAL, "al": C.VISTE_AL}
    liv = {"tempo": "mese", "luogo": "area"}
    return {
        "versione": 2,
        "tabelle": {
            "resi": {"tempo": "resi.data_reso", "inserimento": "resi.registrato_il"},
            "ordini": {"tempo": "ordini.data_consegna", "inserimento": "ordini.registrato_il",
                       "modifica": "ordini.aggiornato_il"},
        },
        "registro_modifiche": "registro_modifiche",
        "grana": {"tempo": "giorno", "luogo": "punto_vendita", "prodotto": "articolo"},
        "copertura": {"dal": C.DATA_INIZIO.isoformat(), "aggiornamento": "giornaliero"},
        "consolidamento_giorni": C.CONSOLIDAMENTO_GIORNI,
        "misure": {
            "numero_resi": {"tipo": "flusso", "tabella": "resi", "espressione": "COUNT(*)",
                            "tempo": "resi.data_reso",
                            "dipende_da": ["resi.data_reso", "resi.ordine_id", "ordini.punto_vendita_id",
                                           "punti_vendita.area_id"]},
            "numero_ordini": {"tipo": "flusso", "tabella": "ordini", "espressione": "COUNT(*)",
                              "tempo": "ordini.data_consegna",
                              "dipende_da": ["ordini.data_consegna", "ordini.punto_vendita_id",
                                             "punti_vendita.area_id"]},
            "tasso_reso": {"tipo": "rapporto", "numeratore": "numero_resi", "denominatore": "numero_ordini"},
        },
        "parametri_richiesti": [{"nome": "periodo"}],
        "viste_testo": [
            {"misura": "numero_resi", "livelli": liv, "periodo": periodo, "compilata_il": tc,
             "query": "numero_resi_per_mese_e_area.sql"},
            {"misura": "numero_ordini", "livelli": liv, "periodo": periodo, "compilata_il": tc,
             "query": "numero_ordini_per_mese_e_area.sql"},
        ],
        "non_usare_quando": ["definizione del tasso di reso", "procedura di rimborso",
                             "cause note di un aumento dei resi"],
        "usare_quando": ["elenchi di resi", "resi per motivo", "confronti tra singoli articoli"],
        "query_verificate": ["numero_resi_per_mese_e_area.sql", "numero_ordini_per_mese_e_area.sql"],
    }


def _contratto_vendite_v2(tc):
    return {
        "versione": 2,
        "tabelle": {
            "ordini": {"tempo": "ordini.data_consegna", "inserimento": "ordini.registrato_il",
                       "modifica": "ordini.aggiornato_il"},
        },
        "registro_modifiche": "registro_modifiche",
        "grana": {"tempo": "giorno", "luogo": "punto_vendita", "prodotto": "articolo"},
        "copertura": {"dal": C.DATA_INIZIO.isoformat(), "aggiornamento": "giornaliero"},
        "consolidamento_giorni": C.CONSOLIDAMENTO_GIORNI,
        "misure": {
            "fatturato": {"tipo": "flusso", "tabella": "ordini",
                          "espressione": "ROUND(SUM(ordini.importo), 2)", "tempo": "ordini.data_consegna",
                          "dipende_da": ["ordini.importo", "ordini.data_consegna",
                                         "ordini.punto_vendita_id", "punti_vendita.area_id"]},
        },
        "parametri_richiesti": [{"nome": "periodo", "predefinito": "ultimo_mese_chiuso"}],
        "viste_testo": [
            {"misura": "fatturato", "livelli": {"tempo": "mese", "luogo": "area"},
             "periodo": {"dal": C.VISTE_DAL, "al": C.VISTE_AL}, "compilata_il": tc,
             "query": "fatturato_per_mese_e_area.sql"},
        ],
        "non_usare_quando": ["definizione di fatturato", "cause della stagionalità"],
        "usare_quando": ["elenchi di ordini", "ordini sopra una soglia di importo"],
        "query_verificate": ["fatturato_per_mese_e_area.sql"],
    }


def _frontmatter_resi_v1(tc, dal, al):
    liv = {"tempo": "mese", "luogo": "area"}
    periodo = "%s / %s" % (dal, al)
    return {
        "pagina": "Resi e rimborsi",
        "tipo": "pagina_con_dati",
        "compilata_il": tc,
        "viste_testo": [
            {"misura": "tasso_reso", "livelli": liv, "periodo": periodo, "unita": "percento", "decimali": 1},
            {"misura": "numero_resi", "livelli": liv, "periodo": periodo, "unita": "unita", "decimali": 0},
        ],
        "dati": {
            "tabelle": ["resi", "ordini"],
            "grana": {"tempo": "giorno", "luogo": "punto_vendita", "prodotto": "articolo"},
            "copertura": "dal %s, aggiornata ogni notte" % C.DATA_INIZIO.isoformat(),
            "colonna_modifica": ["resi.registrato_il", "ordini.aggiornato_il"],
            "misure": {
                "tasso_reso": {"formula": "resi / ordini consegnati", "sommabile": False},
                "numero_resi": {"formula": "count(*)", "sommabile": True},
            },
            "parametri_richiesti": ["periodo"],
            "usare_quando": ["elenchi di resi", "singoli prodotti", "confronti tra periodi"],
            "non_usare_quando": ["definizione di tasso di reso", "procedura di rimborso"],
            "query_verificate": ["numero_resi_per_mese_e_area.sql", "numero_ordini_per_mese_e_area.sql"],
        },
    }


def _frontmatter_vendite_v1(tc, dal, al):
    return {
        "pagina": "Andamento vendite per area",
        "tipo": "pagina_con_dati",
        "compilata_il": tc,
        "viste_testo": [
            {"misura": "fatturato", "livelli": {"tempo": "mese", "luogo": "area"},
             "periodo": "%s / %s" % (dal, al), "unita": "migliaia_euro", "decimali": 1},
        ],
        "dati": {
            "tabelle": ["ordini"],
            "grana": {"tempo": "giorno", "luogo": "punto_vendita", "prodotto": "articolo"},
            "copertura": "dal %s, aggiornata ogni notte" % C.DATA_INIZIO.isoformat(),
            "colonna_modifica": ["ordini.aggiornato_il"],
            "misure": {
                "fatturato": {"formula": "somma degli importi degli ordini consegnati", "sommabile": True},
            },
            "parametri_richiesti": ["periodo"],
            "usare_quando": ["elenchi di ordini", "singoli prodotti", "confronti tra periodi"],
            "non_usare_quando": ["definizione di fatturato", "cause della stagionalità"],
            "query_verificate": ["fatturato_per_mese_e_area.sql"],
        },
    }


# --------------------------------------------------------------- compilazione

def data_ultimo_caricamento(conn):
    """Data dell'ultimo caricamento annotato nel registro indicato dallo schema della wiki."""
    reg = SCHEMA_FRONTMATTER["registro_caricamenti"]
    return conn.execute("SELECT %s FROM %s ORDER BY %s DESC LIMIT 1"
                        % (reg["data"], reg["tabella"], reg["identificativo"])).fetchone()[0]


def compila(conn, cartella, versione, tc=None, dal=None, al=None):
    """Scrive le pagine nella cartella a partire dallo stato del database `conn`.

    La data di compilazione `tc` dichiarata nelle viste e' la data dell'ultimo
    caricamento presente nel database: il controllo di freschezza la confronta
    con le date di registrazione, e presuppone che ogni caricamento contenga
    tutte le registrazioni fino alla propria data.
    """
    tc = tc or data_ultimo_caricamento(conn)
    dal, al = dal or C.VISTE_DAL, al or C.VISTE_AL
    mesi = semantica.mesi_tra(dal, al)
    resi = calcola_vista(conn, "numero_resi", dal, al)
    ordini = calcola_vista(conn, "numero_ordini", dal, al)
    fatturato = calcola_vista(conn, "fatturato", dal, al)
    os.makedirs(os.path.join(cartella, "query"), exist_ok=True)
    for nome, sql in QUERY_VERIFICATE.items():
        with open(os.path.join(cartella, "query", nome), "w", encoding="utf-8") as f:
            f.write(sql + "\n")

    def sezione(viste):
        parti = [pagine.SEZIONE_DATI, "",
                 "Valori calcolati sui dati registrati entro il %s." % tc, ""]
        for titolo, nome, celle, formato in viste:
            parti += ["### " + titolo, "", "<!-- vista: %s -->" % nome,
                      pagine.tabella_markdown(mesi, aree(conn), celle, formato), ""]
        return "\n".join(parti)

    testuale = {"tipo": "pagina_testuale", "compilata_il": tc}
    pagine.scrivi(os.path.join(cartella, "politica-di-reso.md"),
                  dict(titolo="Politica di reso", fonti=["procedura-operativa-PR-07.pdf"], **testuale),
                  POLITICA)
    pagine.scrivi(os.path.join(cartella, "glossario-indicatori.md"),
                  dict(titolo="Glossario degli indicatori", fonti=["procedura-operativa-PR-07.pdf"],
                       **testuale), GLOSSARIO)
    pagine.scrivi(os.path.join(cartella, "schema.md"), SCHEMA_FRONTMATTER, SCHEMA)
    for nome, testo in (("index.md", _indice(versione, tc)), ("log.md", _registro(tc))):
        with open(os.path.join(cartella, nome), "w", encoding="utf-8") as f:
            f.write(testo)

    if versione == 2:
        fonti = ["procedura-operativa-PR-07.pdf", "verbale-direzione-commerciale-2026-10-14.md"]
        c_resi, c_vend = _contratto_resi_v2(tc), _contratto_vendite_v2(tc)
        if (dal, al) != (C.VISTE_DAL, C.VISTE_AL):
            for c in (c_resi, c_vend):
                for v in c["viste_testo"]:
                    v["periodo"] = {"dal": dal, "al": al}
        pagine.scrivi(
            os.path.join(cartella, "resi-e-rimborsi.md"),
            {"titolo": "Resi e rimborsi", "tipo": "pagina_con_dati", "compilata_il": tc, "fonti": fonti,
             "contratto": c_resi},
            PROSA_RESI % {"riporta": "il numero di resi e il numero di ordini consegnati, dai quali si "
                                     "ricava il tasso di reso"}
            + "\n" + sezione([
                ("Numero di resi per mese e area", "numero_resi", resi, pagine.fmt_intero),
                ("Numero di ordini consegnati per mese e area", "numero_ordini", ordini, pagine.fmt_intero),
            ]))
        pagine.scrivi(
            os.path.join(cartella, "andamento-vendite-per-area.md"),
            {"titolo": "Andamento vendite per area", "tipo": "pagina_con_dati", "compilata_il": tc,
             "fonti": ["verbale-direzione-commerciale-2026-10-14.md"], "contratto": c_vend},
            PROSA_VENDITE % {"riporta": "il fatturato in euro"}
            + "\n" + sezione([
                ("Fatturato per mese e area (euro)", "fatturato", fatturato, pagine.fmt_euro),
            ]))
    else:
        tasso = {k: round(100.0 * resi[k] / ordini[k], 1) if ordini[k] else 0.0 for k in resi}
        migliaia = {k: round(v / 1000.0, 1) for k, v in fatturato.items()}
        pagine.scrivi(
            os.path.join(cartella, "resi-e-rimborsi.md"), _frontmatter_resi_v1(tc, dal, al),
            PROSA_RESI % {"riporta": "il tasso di reso e il numero di resi"}
            + "\n" + sezione([
                ("Tasso di reso per mese e area (%)", "tasso_reso", tasso,
                 lambda x: pagine.fmt_decimale(x, 1) + "%"),
                ("Numero di resi per mese e area", "numero_resi", resi, pagine.fmt_intero),
            ]))
        pagine.scrivi(
            os.path.join(cartella, "andamento-vendite-per-area.md"), _frontmatter_vendite_v1(tc, dal, al),
            PROSA_VENDITE % {"riporta": "il fatturato in migliaia di euro"}
            + "\n" + sezione([
                ("Fatturato per mese e area (migliaia di euro)", "fatturato", migliaia,
                 lambda x: pagine.fmt_decimale(x, 1)),
            ]))
    return pagine.carica_wiki(cartella)

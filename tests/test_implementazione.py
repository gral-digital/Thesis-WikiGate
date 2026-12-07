"""Test dell'implementazione di riferimento.

Uso, dalla radice del repository:

    python3 -m unittest discover -s tests -v
"""
import copy
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from datetime import date

RADICE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RADICE, "src"))
sys.path.insert(0, RADICE)

from kbwiki import (compila_wiki, config as C, contratto, esecutore_sql, freschezza, lint,  # noqa: E402
                    risolutore, semantica, strumenti, viste, yamlmin)
from valutazione import (configurazioni, costi, esegui, protocollo_llm, sensibilita,  # noqa: E402
                         verita)

_TMP = tempfile.TemporaryDirectory()
P = None
SCHEMA = None
WIKI_V2 = os.path.join(_TMP.name, "wiki", "v2")
RESI, VENDITE = "resi-e-rimborsi", "andamento-vendite-per-area"
TUTTE_LE_TABELLE = {"aree", "punti_vendita", "articoli", "ordini", "resi", "registro_modifiche", "caricamenti"}


def setUpModule():
    global P, SCHEMA
    P = esegui.prepara(radice=_TMP.name)
    SCHEMA = semantica.Schema(P["wiki"][2]["schema"].frontmatter)


def tearDownModule():
    _TMP.cleanup()


def _sel(tempo, luogo=None, prodotto=None):
    return {"tempo": tempo, "luogo": luogo or {"livello": "nazione", "valore": C.NAZIONE},
            "prodotto": prodotto or {"livello": "tutti"}}


def _mese(valore):
    return {"livello": "mese", "valore": valore}


def _area(valore):
    return {"livello": "area", "valore": valore}


def _pagine_modificate(nome, modifica):
    """Copia delle pagine della proposta in cui il contratto di una pagina e' stato modificato."""
    pagine_mod = dict(P["wiki"][2])
    pagina = copy.copy(pagine_mod[nome])
    pagina.frontmatter = copy.deepcopy(pagina.frontmatter)
    modifica(pagina.frontmatter["contratto"])
    pagine_mod[nome] = pagina
    return pagine_mod


def _esecutore(db=None):
    return esecutore_sql.Esecutore(db or P["db_t1"], strumenti.perimetro(P["wiki"][2]))


def _copia_db(nome, *istruzioni):
    """Copia dello stato delle domande, modificata dalle istruzioni SQL indicate (testo, parametri)."""
    percorso = os.path.join(_TMP.name, nome)
    shutil.copyfile(P["db_t1"], percorso)
    if istruzioni:
        conn = sqlite3.connect(percorso)
        for sql, parametri in istruzioni:
            conn.execute(sql, parametri)
        conn.commit()
        conn.close()
    return percorso


NUOVO_CARICAMENTO = ("INSERT INTO caricamenti (eseguito_il) VALUES ('2026-11-21')", ())
_JOIN_AREA = ("JOIN punti_vendita ON punti_vendita.id = ordini.punto_vendita_id "
              "JOIN aree ON aree.id = punti_vendita.area_id ")


def _celle_cambiate(db, misura):
    """Celle (mese, area) il cui valore vero differisce tra lo stato della compilazione e il database dato."""
    t0, t1 = verita.Dati(P["db_t0"]), verita.Dati(db)
    return {(m, a) for m in semantica.mesi_tra(C.VISTE_DAL, C.VISTE_AL) for a in C.AREE
            if not verita.coincide(t0.valore(misura, _sel(_mese(m), _area(a))),
                                   t1.valore(misura, _sel(_mese(m), _area(a))))}


class TestYaml(unittest.TestCase):
    def test_andata_e_ritorno_sui_frontmatter(self):
        for versione in (1, 2):
            for pagina in P["wiki"][versione].values():
                if pagina.frontmatter:
                    self.assertEqual(yamlmin.carica(yamlmin.scrivi(pagina.frontmatter)), pagina.frontmatter)

    def test_stringhe_ambigue_tra_virgolette(self):
        d = {"a": "dal 2024-01-01, aggiornata ogni notte", "b": "true", "c": "12", "d": ["x, y", "z"]}
        self.assertEqual(yamlmin.carica(yamlmin.scrivi(d)), d)


class TestSchemaDellaWiki(unittest.TestCase):
    def test_gerarchie_e_relazioni_lette_da_schema_md(self):
        self.assertEqual(SCHEMA.gerarchie["luogo"], ["punto_vendita", "area", "nazione"])
        self.assertEqual(SCHEMA.massimo, {"tempo": "anno", "luogo": "nazione", "prodotto": "tutti"})
        self.assertEqual([j.split(" ON ")[0] for j in SCHEMA.percorso("resi", "aree")],
                         ["ordini", "punti_vendita", "aree"])
        self.assertEqual(SCHEMA.percorso("ordini", "resi", anche_inverso=True),
                         ["resi ON resi.ordine_id = ordini.id"])
        with self.assertRaises(ValueError):
            SCHEMA.percorso("aree", "resi")  # le relazioni si seguono dalla tabella figlia alla madre

    def test_perimetro_ricavato_dai_contratti_e_dalle_relazioni(self):
        self.assertEqual(strumenti.perimetro(P["wiki"][2]), TUTTE_LE_TABELLE)
        solo_vendite = {n: p for n, p in P["wiki"][2].items() if n != RESI}
        self.assertEqual(strumenti.perimetro(solo_vendite), TUTTE_LE_TABELLE - {"resi"})


class TestContratto(unittest.TestCase):
    def setUp(self):
        self.c = copy.deepcopy(P["wiki"][2][RESI].frontmatter["contratto"])

    def test_contratti_validi(self):
        for pagina in P["wiki"][2].values():
            if pagina.ha_dati:
                contratto.convalida(pagina.frontmatter["contratto"], SCHEMA)

    def test_campo_obbligatorio_mancante(self):
        del self.c["grana"]
        with self.assertRaises(contratto.ContrattoNonValido):
            contratto.convalida(self.c, SCHEMA)

    def test_rapporto_non_memorizzabile(self):
        self.c["viste_testo"].append(dict(self.c["viste_testo"][0], misura="tasso_reso"))
        with self.assertRaisesRegex(contratto.ContrattoNonValido, "rapporto"):
            contratto.convalida(self.c, SCHEMA)

    def test_dipendenza_fuori_dalle_tabelle(self):
        self.c["misure"]["numero_resi"]["dipende_da"].append("clienti.id")
        with self.assertRaisesRegex(contratto.ContrattoNonValido, "dipendenza"):
            contratto.convalida(self.c, SCHEMA)

    def test_vista_piu_fine_della_grana(self):
        self.c["grana"]["tempo"] = "trimestre"
        with self.assertRaisesRegex(contratto.ContrattoNonValido, "grana"):
            contratto.convalida(self.c, SCHEMA)

    def test_livello_non_previsto_dallo_schema_della_wiki(self):
        self.c["viste_testo"][0]["livelli"]["luogo"] = "regione"
        with self.assertRaisesRegex(contratto.ContrattoNonValido, "regione"):
            contratto.convalida(self.c, SCHEMA)

    def test_dipende_da_obbligatorio(self):
        del self.c["misure"]["numero_resi"]["dipende_da"]
        with self.assertRaisesRegex(contratto.ContrattoNonValido, "dipende_da"):
            contratto.convalida(self.c, SCHEMA)

    def test_dipendenza_dalla_gerarchia_dichiarata(self):
        # le misure del caso di studio dipendono anche dall'attribuzione dei punti vendita alle aree
        for misura in ("numero_resi", "numero_ordini"):
            self.assertIn("punti_vendita.area_id", self.c["misure"][misura]["dipende_da"])

    def test_tabella_senza_data_di_inserimento_ammessa(self):
        del self.c["tabelle"]["resi"]["inserimento"]
        contratto.convalida(self.c, SCHEMA)
        self.assertIsNone(contratto.normalizza({"contratto": self.c}, SCHEMA)["tabelle"]["resi"]["inserimento"])

    def test_parametri_richiesti_previsti_dallo_schema(self):
        self.c["parametri_richiesti"] = [{"nome": "prodotto", "predefinito": "tutti"}, {"nome": "luogo"}]
        contratto.convalida(self.c, SCHEMA)
        self.c["parametri_richiesti"] = [{"nome": "cliente"}]
        with self.assertRaisesRegex(contratto.ContrattoNonValido, "cliente"):
            contratto.convalida(self.c, SCHEMA)
        self.c["parametri_richiesti"] = [{"nome": "luogo", "predefinito": "area"}]
        with self.assertRaisesRegex(contratto.ContrattoNonValido, "predefinito"):
            contratto.convalida(self.c, SCHEMA)


class TestViste(unittest.TestCase):
    def setUp(self):
        self.pagina = P["wiki"][2][RESI]
        self.c = contratto.normalizza(self.pagina.frontmatter, SCHEMA)

    def piano(self, misura, selezioni, c=None, tipi="tipizzato", pagina=None):
        return viste.piano_derivazione(SCHEMA, c or self.c, pagina or self.pagina,
                                       {"misura": misura, "selezioni": selezioni}, tipi)

    def test_flusso_si_somma_su_tempo_e_luogo(self):
        piano, _ = self.piano("numero_resi", _sel({"livello": "trimestre", "valore": "2026-T1"}))
        self.assertEqual(len(piano.celle()), 3 * len(C.AREE))
        atteso = sum(self.pagina.viste["numero_resi"][(m, a)]
                     for m in ("2026-01", "2026-02", "2026-03") for a in C.AREE)
        self.assertEqual(viste.valore_dal_testo(self.pagina, piano), atteso)

    def test_rapporto_dai_componenti(self):
        sel = _sel({"livello": "trimestre", "valore": "2026-T2"}, _area("Veneto"))
        piano, _ = self.piano("tasso_reso", sel)
        mesi = ("2026-04", "2026-05", "2026-06")
        atteso = (sum(self.pagina.viste["numero_resi"][(m, "Veneto")] for m in mesi)
                  / sum(self.pagina.viste["numero_ordini"][(m, "Veneto")] for m in mesi))
        self.assertAlmostEqual(viste.valore_dal_testo(self.pagina, piano), atteso, places=12)
        ingenuo, _ = self.piano("tasso_reso", sel, tipi="ingenuo")
        self.assertNotAlmostEqual(viste.valore_dal_testo(self.pagina, ingenuo), atteso, places=9)

    def test_livello_piu_fine_non_derivabile(self):
        for sel in (_sel({"livello": "giorno", "valore": "2026-08-15"}),
                    _sel(_mese("2026-08"), {"livello": "punto_vendita", "valore": "Lazio 1"}),
                    _sel(_mese("2026-08"), None, {"livello": "categoria", "valore": "Casa"})):
            piano, motivo = self.piano("numero_resi", sel)
            self.assertIsNone(piano)
            self.assertIn("fine", motivo)

    def test_periodo_fuori_copertura(self):
        piano, motivo = self.piano("numero_resi", _sel(_mese("2025-09")))
        self.assertIsNone(piano)
        self.assertIn("periodo", motivo)
        piano, _ = self.piano("numero_resi", _sel({"livello": "anno", "valore": "2026"}))
        self.assertIsNone(piano)  # l'anno non e' interamente coperto

    def test_luogo_non_riportato(self):
        piano, motivo = self.piano("numero_resi", _sel(_mese("2026-08"), _area("Toscana")))
        self.assertIsNone(piano)
        self.assertIn("luogo", motivo)

    def test_stock_non_si_somma_nel_tempo(self):
        c = copy.deepcopy(self.c)
        c["misure"]["numero_resi"]["tipo"] = "stock"
        piano, motivo = self.piano("numero_resi", _sel({"livello": "trimestre", "valore": "2026-T1"}), c)
        self.assertIsNone(piano)
        self.assertIn("stock", motivo)
        piano, _ = self.piano("numero_resi", _sel(_mese("2026-01")), c)
        self.assertEqual(len(piano.celle()), len(C.AREE))  # lungo il luogo si somma

    def test_variante_di_base_rapporto_solo_allo_stesso_livello(self):
        pagina1 = P["wiki"][1][RESI]
        c1 = contratto.normalizza(pagina1.frontmatter, SCHEMA)
        piano, _ = self.piano("tasso_reso", _sel(_mese("2026-08"), _area("Lazio")), c1, pagina=pagina1)
        self.assertEqual(piano.combinazione, "lettura")
        piano, motivo = self.piano("tasso_reso", _sel({"livello": "trimestre", "valore": "2026-T3"},
                                                      _area("Lazio")), c1, pagina=pagina1)
        self.assertIsNone(piano)
        self.assertIn("sommabile", motivo)

    def test_somma_di_importi_arrotondata_ai_centesimi(self):
        pagina = P["wiki"][2][VENDITE]
        c = contratto.normalizza(pagina.frontmatter, SCHEMA)
        piano, _ = self.piano("fatturato", _sel({"livello": "trimestre", "valore": "2026-T1"}), c, pagina=pagina)
        valore = viste.valore_dal_testo(pagina, piano)
        self.assertEqual(valore, round(valore, 2))


class TestEsecutore(unittest.TestCase):
    def setUp(self):
        self.e = esecutore_sql.Esecutore(P["db_t1"], ["ordini", "resi"])

    def tearDown(self):
        self.e.chiudi()

    def test_select_ammessa(self):
        self.assertGreater(self.e.esegui("SELECT COUNT(*) FROM ordini")[0][0], 0)

    def test_piu_istruzioni_rifiutate(self):
        for sql in ("COMMIT; DROP TABLE ordini", "SELECT 1; SELECT 2", "SELECT 1; DELETE FROM ordini"):
            with self.assertRaises(esecutore_sql.QueryRifiutata):
                self.e.esegui(sql)

    def test_punto_e_virgola_in_una_stringa(self):
        self.assertEqual(self.e.esegui("SELECT 'a;b'")[0][0], "a;b")

    def test_scritture_rifiutate(self):
        for sql in ("DELETE FROM ordini", "UPDATE ordini SET importo = 0", "DROP TABLE ordini",
                    "WITH x AS (SELECT 1) DELETE FROM ordini"):
            with self.assertRaises(esecutore_sql.QueryRifiutata):
                self.e.esegui(sql)

    def test_tabella_fuori_perimetro(self):
        for sql in ("SELECT COUNT(*) FROM articoli", "SELECT name FROM sqlite_master"):
            with self.assertRaises(esecutore_sql.QueryRifiutata):
                self.e.esegui(sql)

    def test_limite_di_righe(self):
        with self.assertRaises(esecutore_sql.QueryRifiutata):
            self.e.esegui("SELECT id FROM ordini")


class TestQueryGenerate(unittest.TestCase):
    def test_le_query_generate_dai_contratti_coincidono_con_i_valori_veri(self):
        e = _esecutore()
        contratti = {n: contratto.normalizza(p.frontmatter, SCHEMA)
                     for n, p in P["wiki"][2].items() if p.ha_dati}
        n = 0
        for d in P["domande"]:
            r = d["richiesta"]
            if r["intento"] in ("dato", "ibrido") and r["selezioni"]["tempo"]:
                sql, par = semantica.sql_misura(SCHEMA, contratti[r["pagina"]]["misure_sql"], r["misura"],
                                                r["selezioni"])
                self.assertTrue(verita.coincide(e.esegui(sql, par)[0][0],
                                                P["dati"].valore(r["misura"], r["selezioni"])), d["testo"])
                n += 1
        e.chiudi()
        self.assertGreater(n, 150)

    def test_i_periodi_calcolati_dai_due_codici_coincidono(self):
        for livello, valore in (("giorno", "2026-08-15"), ("mese", "2024-02"), ("mese", "2026-12"),
                                ("trimestre", "2025-T4"), ("trimestre", "2026-T1"), ("anno", "2025")):
            d0, d1 = semantica.intervallo(livello, valore)
            self.assertEqual(verita.periodo(livello, valore), (d0.isoformat(), d1.isoformat()))
            self.assertEqual(verita.mesi(livello, valore), semantica.mesi_del_periodo(livello, valore))


class TestFreschezza(unittest.TestCase):
    def celle(self, criterio, pagina, misura, c=None, per_caricamento=True, db=None):
        e = _esecutore(db)
        c = c or contratto.normalizza(P["wiki"][2][pagina].frontmatter, SCHEMA)
        ctl = freschezza.Controllore(e, SCHEMA, criterio=criterio, per_caricamento=per_caricamento,
                                     consolidamento=False)
        tutte = [(m, a) for m in semantica.mesi_tra(C.VISTE_DAL, C.VISTE_AL) for a in C.AREE]
        out = ctl.celle_superate(pagina, c, misura, tutte)
        controlli = e.contatori["controllo"]
        e.chiudi()
        return out, controlli

    def test_dipendenza_coincide_con_le_celle_davvero_cambiate(self):
        for pagina, misura in ((VENDITE, "fatturato"), (RESI, "numero_resi"), (RESI, "numero_ordini")):
            self.assertEqual(self.celle("dipendenza", pagina, misura)[0], _celle_cambiate(P["db_t1"], misura),
                             misura)
        self.assertEqual(len(_celle_cambiate(P["db_t1"], "fatturato")), 8)

    def test_dipendenza_rileva_le_righe_registrate_in_ritardo(self):
        # nell'istanza di riferimento nessun reso tardivo ricade nei mesi coperti: se ne aggiungono
        # uno e un ordine, registrati dopo la compilazione e gia' caricati
        conn = sqlite3.connect(P["db_t1"])
        ordine = conn.execute(
            "SELECT ordini.id FROM ordini " + _JOIN_AREA + "WHERE aree.nome = 'Veneto' AND ordini.data_consegna "
            "BETWEEN '2026-09-01' AND '2026-09-10' AND ordini.id NOT IN (SELECT ordine_id FROM resi) LIMIT 1"
        ).fetchone()[0]
        punto = conn.execute("SELECT id FROM punti_vendita WHERE nome = 'Lazio 2'").fetchone()[0]
        conn.close()
        db = _copia_db(
            "con_registrazioni_tardive.sqlite",
            ("INSERT INTO resi (ordine_id, data_reso, motivo, importo_rimborsato, registrato_il) "
             "VALUES (?, '2026-09-20', 'difettoso', 10.0, '2026-11-10')", (ordine,)),
            ("INSERT INTO ordini (data_consegna, punto_vendita_id, articolo_id, quantita, importo, registrato_il, "
             "aggiornato_il) VALUES ('2026-07-30', ?, 1, 1, 50.0, '2026-11-12', '2026-11-12')", (punto,)))
        for per_caricamento in (True, False):
            resi, _ = self.celle("dipendenza", RESI, "numero_resi", per_caricamento=per_caricamento, db=db)
            ordini, _ = self.celle("dipendenza", RESI, "numero_ordini", per_caricamento=per_caricamento, db=db)
            if per_caricamento:  # per caricamento le celle sono individuate una per una
                self.assertEqual(resi, {("2026-09", "Veneto")})
                self.assertEqual(ordini, {("2026-07", "Lazio")})
                self.assertEqual(resi, _celle_cambiate(db, "numero_resi"))
                self.assertEqual(ordini, _celle_cambiate(db, "numero_ordini"))
            else:  # per domanda l'esito riguarda l'intera richiesta
                self.assertTrue(resi and ordini)

    def test_per_riga_produce_falsi_allarmi(self):
        per_riga, _ = self.celle("riga", RESI, "numero_resi")
        per_dipendenza, _ = self.celle("dipendenza", RESI, "numero_resi")
        self.assertTrue(per_dipendenza <= per_riga)
        self.assertGreater(len(per_riga), len(per_dipendenza))

    def test_consolidamento(self):
        self.assertTrue(freschezza.consolidata("2026-06", "2026-10-31", 120))
        self.assertFalse(freschezza.consolidata("2026-07", "2026-10-31", 120))
        self.assertFalse(freschezza.consolidata("2026-06", "2026-10-31", None))

    def test_senza_registro_delle_modifiche_si_ricade_sul_controllo_per_riga(self):
        c = contratto.normalizza(P["wiki"][2][RESI].frontmatter, SCHEMA)
        c["registro_modifiche"] = None
        senza_registro, controlli = self.celle("dipendenza", RESI, "numero_resi", c)
        self.assertEqual(senza_registro, self.celle("riga", RESI, "numero_resi")[0])
        self.assertEqual(controlli, 1)

    def test_senza_date_la_verifica_non_e_possibile_e_si_scende(self):
        c = contratto.normalizza(P["wiki"][2][RESI].frontmatter, SCHEMA)
        c["registro_modifiche"] = None
        for tabella in c["tabelle"].values():
            tabella["inserimento"] = tabella["modifica"] = None
        for per_caricamento in (True, False):
            superate, controlli = self.celle("dipendenza", RESI, "numero_resi", c, per_caricamento)
            self.assertEqual(len(superate), 12 * len(C.AREE))  # tutte trattate come superate
            self.assertEqual(controlli, 0)

    def test_per_domanda_e_per_caricamento_concordano(self):
        c = contratto.normalizza(P["wiki"][2][VENDITE].frontmatter, SCHEMA)
        tutte, _ = self.celle("dipendenza", VENDITE, "fatturato")
        e = _esecutore()
        ctl = freschezza.Controllore(e, SCHEMA, per_caricamento=False, consolidamento=False)
        for mese in ("2026-07", "2026-08", "2026-09"):
            for area in C.AREE:
                cella = (mese, area)
                self.assertEqual(bool(ctl.celle_superate(VENDITE, c, "fatturato", [cella])), cella in tutte)
        e.chiudi()

    def test_modifica_alla_gerarchia_rende_superata_la_vista(self):
        conn = sqlite3.connect(P["db_t1"])
        punto = conn.execute("SELECT id FROM punti_vendita WHERE nome = 'Piemonte 3'").fetchone()[0]
        lazio = conn.execute("SELECT id FROM aree WHERE nome = 'Lazio'").fetchone()[0]
        conn.close()
        db = _copia_db(
            "con_gerarchia_modificata.sqlite",
            ("UPDATE punti_vendita SET area_id = ? WHERE id = ?", (lazio, punto)),
            ("INSERT INTO registro_modifiche (tabella, riga_id, colonna, registrato_il) "
             "VALUES ('punti_vendita', ?, 'area_id', '2026-11-21')", (punto,)),
            NUOVO_CARICAMENTO)
        vero = verita.Dati(db)
        # gennaio 2026 e' consolidato: il controllo sulle righe dei fatti non verrebbe nemmeno eseguito
        for per_caricamento in (True, False):
            e = _esecutore(db)
            ris = risolutore.Risolutore(P["wiki"][2], e, risolutore.Opzioni(per_caricamento=per_caricamento),
                                        oggi=C.DATA_DOMANDE)
            for pagina, misura in ((RESI, "numero_resi"), (VENDITE, "fatturato")):
                for area in ("Piemonte", "Lazio"):
                    sel = _sel(_mese("2026-01"), _area(area))
                    esito = ris.risolvi({"intento": "dato", "pagina": pagina, "misura": misura, "selezioni": sel})
                    self.assertEqual((esito["esito"], esito["motivo"]),
                                     ("dati", "gerarchia modificata dopo la compilazione"))
                    self.assertTrue(verita.coincide(esito["valore"], vero.valore(misura, sel)))
            e.chiudi()

        # senza la dipendenza dichiarata la modifica passa inosservata e il valore del testo e' sbagliato
        def senza_gerarchia(c):
            for m in c["misure"].values():
                if "dipende_da" in m:
                    m["dipende_da"].remove("punti_vendita.area_id")

        e = _esecutore(db)
        ris = risolutore.Risolutore(_pagine_modificate(RESI, senza_gerarchia), e, oggi=C.DATA_DOMANDE)
        sel = _sel({"livello": "trimestre", "valore": "2026-T1"}, _area("Piemonte"))
        esito = ris.risolvi({"intento": "dato", "pagina": RESI, "misura": "numero_ordini", "selezioni": sel})
        self.assertEqual(esito["esito"], "testo")
        self.assertFalse(verita.coincide(esito["valore"], vero.valore("numero_ordini", sel)))
        e.chiudi()

    def test_membro_comparso_dopo_la_compilazione(self):
        db = _copia_db(
            "con_area_nuova.sqlite",
            ("INSERT INTO aree (id, nome) VALUES (6, 'Toscana')", ()),
            ("INSERT INTO punti_vendita (id, nome, area_id, citta) VALUES (16, 'Toscana 1', 6, 'Firenze')", ()),
            ("INSERT INTO ordini (data_consegna, punto_vendita_id, articolo_id, quantita, importo, registrato_il, "
             "aggiornato_il) VALUES ('2026-09-15', 16, 1, 1, 100.0, '2026-11-21', '2026-11-21')", ()),
            NUOVO_CARICAMENTO)
        vero = verita.Dati(db)
        for per_caricamento in (True, False):
            e = _esecutore(db)
            ris = risolutore.Risolutore(P["wiki"][2], e, risolutore.Opzioni(per_caricamento=per_caricamento),
                                        oggi=C.DATA_DOMANDE)
            nazione = _sel(_mese("2026-09"))
            esito = ris.risolvi({"intento": "dato", "pagina": RESI, "misura": "numero_ordini",
                                 "selezioni": nazione})
            self.assertEqual(esito["esito"], "dati")  # il totale del testo non comprende la nuova area
            self.assertEqual(esito["valore"], vero.valore("numero_ordini", nazione))
            esito = ris.risolvi({"intento": "dato", "pagina": RESI, "misura": "numero_ordini",
                                 "selezioni": _sel(_mese("2026-09"), _area("Lazio"))})
            self.assertEqual(esito["esito"], "testo")  # le aree gia' note non sono toccate
            e.chiudi()

    def test_un_nuovo_caricamento_viene_rilevato(self):
        db = _copia_db("con_nuovo_caricamento.sqlite")
        s = strumenti.Strumenti(WIKI_V2, db, oggi=C.DATA_DOMANDE)
        richiesta = (VENDITE, "fatturato", _mese("2026-09"), _area("Lazio"))
        prima = s.risolvi(*richiesta)
        self.assertEqual((prima["esito"], prima["al"]), ("testo", C.DATA_COMPILAZIONE.isoformat()))
        # il caricamento del giorno dopo porta la rettifica di un ordine di settembre nel Lazio
        conn = sqlite3.connect(db)
        ordine = conn.execute(
            "SELECT ordini.id FROM ordini JOIN punti_vendita ON punti_vendita.id = ordini.punto_vendita_id "
            "JOIN aree ON aree.id = punti_vendita.area_id WHERE aree.nome = 'Lazio' "
            "AND ordini.data_consegna BETWEEN '2026-09-01' AND '2026-09-30' LIMIT 1").fetchone()[0]
        conn.execute("UPDATE ordini SET importo = importo - 1, aggiornato_il = '2026-11-21' WHERE id = ?",
                     (ordine,))
        conn.execute("INSERT INTO registro_modifiche (tabella, riga_id, colonna, registrato_il) "
                     "VALUES ('ordini', ?, 'importo', '2026-11-21')", (ordine,))
        conn.execute("INSERT INTO caricamenti (eseguito_il) VALUES ('2026-11-21')")
        conn.commit()
        conn.close()
        dopo = s.risolvi(*richiesta)
        self.assertEqual((dopo["esito"], dopo["fonte"], dopo["al"]), ("dati", "database", "2026-11-21"))
        self.assertAlmostEqual(dopo["valore"], prima["valore"] - 1, places=2)
        self.assertEqual(dopo["motivo"], "dati modificati dopo la compilazione")


class TestProcedura(unittest.TestCase):
    def risolutore(self, pagine=None, oggi=None, **opzioni):
        e = _esecutore()
        self.addCleanup(e.chiudi)
        return risolutore.Risolutore(pagine or P["wiki"][2], e, risolutore.Opzioni(**opzioni),
                                     oggi=oggi or C.DATA_DOMANDE)

    def richiesta(self, pagina, misura, tempo, luogo=None):
        return {"intento": "dato", "pagina": pagina, "misura": misura,
                "selezioni": {"tempo": tempo, "luogo": luogo, "prodotto": None}}

    def test_la_proposta_prende_tutte_le_decisioni_corrette(self):
        testi = esegui.testi_per_costi(_TMP.name, P["db_t1"])
        righe, _ = configurazioni.esegui("proposta_v2", P["domande"], P["wiki"], P["db_t1"], P["dati"],
                                         C.DATA_DOMANDE, testi)
        self.assertTrue(all(r["decisione_corretta"] and r["risposta_corretta"] for r in righe))

    def test_periodo_mancante(self):
        ris = self.risolutore()
        senza = ris.risolvi(self.richiesta(RESI, "numero_resi", None, _area("Piemonte")))
        self.assertEqual((senza["esito"], senza["motivo"]), ("chiarimento", "manca il periodo"))
        con = ris.risolvi(self.richiesta(VENDITE, "fatturato", None, _area("Piemonte")))
        self.assertEqual(con["esito"], "dati")  # ottobre 2026 non e' coperto dalle viste
        self.assertEqual(len(con["assunzioni"]), 1)
        self.assertIn("ottobre 2026", con["assunzioni"][0])

    def test_senza_controllo_dei_parametri_il_periodo_viene_scelto_senza_dirlo(self):
        esito = self.risolutore(controllo_parametri=False).risolvi(
            self.richiesta(RESI, "numero_resi", None, _area("Piemonte")))
        self.assertEqual((esito["esito"], esito["assunzioni"]), ("dati", []))

    def test_luogo_richiesto_dal_contratto(self):
        def senza_predefinito(c):
            c["parametri_richiesti"].append({"nome": "luogo"})

        def con_predefinito(c):
            c["parametri_richiesti"].append({"nome": "luogo", "predefinito": "nazione"})

        richiesta = self.richiesta(RESI, "numero_resi", _mese("2026-01"))
        esito = self.risolutore(_pagine_modificate(RESI, senza_predefinito)).risolvi(richiesta)
        self.assertEqual((esito["esito"], esito["motivo"]), ("chiarimento", "manca il luogo"))
        esito = self.risolutore(_pagine_modificate(RESI, con_predefinito)).risolvi(richiesta)
        self.assertEqual(esito["esito"], "testo")
        self.assertEqual(esito["assunzioni"], ["luogo non indicato: uso il totale"])
        # se il contratto non lo richiede, il luogo mancante e' il totale e non e' un'assunzione
        esito = self.risolutore().risolvi(richiesta)
        self.assertEqual((esito["esito"], esito["assunzioni"]), ("testo", []))

    def test_alternative_quando_manca_il_luogo(self):
        def richiede_luogo(c):
            c["parametri_richiesti"].append({"nome": "luogo"})

        esito = self.risolutore(_pagine_modificate(RESI, richiede_luogo)).risolvi(
            self.richiesta(RESI, "numero_resi", _mese("2026-01")))
        self.assertEqual(esito["alternative"], sorted(C.AREE) + ["il totale"])

    def test_prodotto_richiesto_dal_contratto(self):
        def senza_predefinito(c):
            c["parametri_richiesti"].append({"nome": "prodotto"})

        def con_predefinito(c):
            c["parametri_richiesti"].append({"nome": "prodotto", "predefinito": "tutti"})

        richiesta = self.richiesta(RESI, "numero_resi", _mese("2026-01"))
        esito = self.risolutore(_pagine_modificate(RESI, senza_predefinito)).risolvi(richiesta)
        self.assertEqual((esito["esito"], esito["motivo"]), ("chiarimento", "manca il prodotto"))
        esito = self.risolutore(_pagine_modificate(RESI, con_predefinito)).risolvi(richiesta)
        self.assertEqual(esito["assunzioni"], ["prodotto non indicato: uso il totale"])

    def test_tabelle_senza_date_la_freschezza_non_e_verificabile(self):
        def senza_date(c):
            del c["registro_modifiche"]
            for tabella in c["tabelle"].values():
                tabella.pop("inserimento", None)
                tabella.pop("modifica", None)

        ris = self.risolutore(_pagine_modificate(RESI, senza_date))
        recente = ris.risolvi(self.richiesta(RESI, "numero_resi", _mese("2026-09"), _area("Lazio")))
        self.assertEqual((recente["esito"], recente["motivo"]), ("dati", "freschezza non verificabile"))
        consolidato = ris.risolvi(self.richiesta(RESI, "numero_resi", _mese("2026-01"), _area("Lazio")))
        self.assertEqual(consolidato["esito"], "testo")  # per i periodi consolidati la validita' e' assunta

    def test_periodo_mancante_senza_parametri_dichiarati(self):
        def senza_parametri(c):
            del c["parametri_richiesti"]

        esito = self.risolutore(_pagine_modificate(RESI, senza_parametri)).risolvi(
            self.richiesta(RESI, "numero_resi", None))
        self.assertEqual(esito["esito"], "chiarimento")

    def test_fonte_e_data_sempre_dichiarate(self):
        # la data delle risposte dai dati e' quella dell'ultimo caricamento, non quella odierna
        ris = self.risolutore(oggi=date(2026, 12, 25))
        for mese, fonte, al in (("2026-01", "testo", C.DATA_COMPILAZIONE.isoformat()),
                                ("2026-10", "database", C.DATA_DOMANDE.isoformat())):
            esito = ris.risolvi(self.richiesta(RESI, "tasso_reso", _mese(mese), _area("Veneto")))
            self.assertEqual((esito["fonte"], esito["al"]), (fonte, al))

    def test_stock_non_si_somma_nel_tempo_nemmeno_nella_discesa(self):
        def come_stock(c):
            c["misure"]["numero_resi"]["tipo"] = "stock"
            del c["misure"]["tasso_reso"]

        ris = self.risolutore(_pagine_modificate(RESI, come_stock))
        esito = ris.risolvi(self.richiesta(RESI, "numero_resi", {"livello": "trimestre", "valore": "2026-T1"}))
        self.assertEqual(esito["esito"], "chiarimento")
        self.assertIn("stock", esito["motivo"])
        esito = ris.risolvi(self.richiesta(RESI, "numero_resi", {"livello": "giorno", "valore": "2026-01-15"}))
        self.assertEqual((esito["esito"], esito["livello"]), ("dati", 2))

    def test_finestra_di_consolidamento_troppo_corta(self):
        # con una finestra di dieci giorni agosto e settembre risultano consolidati: lo strumento
        # risponde dal testo con un valore superato, e il lint segnala la violazione
        def finestra_corta(c):
            c["consolidamento_giorni"] = 10

        pagine_mod = _pagine_modificate(VENDITE, finestra_corta)
        richiesta = self.richiesta(VENDITE, "fatturato", _mese("2026-09"), _area("Lombardia"))
        esito = self.risolutore(pagine_mod).risolvi(richiesta)
        vero = P["dati"].valore("fatturato", _sel(_mese("2026-09"), _area("Lombardia")))
        self.assertEqual(esito["esito"], "testo")
        self.assertFalse(verita.coincide(esito["valore"], vero))
        rapporto = lint.esegui(pagine_mod, WIKI_V2, P["db_t1"])
        self.assertEqual(len(rapporto["violazioni_consolidamento"]), 8)
        self.assertEqual(self.risolutore().risolvi(richiesta)["esito"], "dati")


class TestStrumenti(unittest.TestCase):
    def setUp(self):
        self.registro = os.path.join(_TMP.name, "decisioni_%s.jsonl" % self.id().split(".")[-1])
        self.s = strumenti.Strumenti(WIKI_V2, P["db_t1"], oggi=C.DATA_DOMANDE, registro=self.registro)

    def test_risolvi_dichiara_fonte_e_data(self):
        r = self.s.risolvi(RESI, "tasso_reso", {"livello": "trimestre", "valore": "2026-T2"}, _area("Veneto"))
        self.assertEqual((r["esito"], r["fonte"], r["al"]), ("testo", "testo", C.DATA_COMPILAZIONE.isoformat()))

    def test_errori_senza_eccezioni(self):
        for risposta in (self.s.risolvi(RESI, "margine", _mese("2026-01")),
                         self.s.risolvi("politica-di-reso", "numero_resi"),
                         self.s.risolvi(RESI, "numero_resi", {"livello": "settimana", "valore": "2026-01"}),
                         self.s.risolvi(RESI, "numero_resi", {"livello": "mese"}),
                         self.s.risolvi(RESI, "numero_resi", {"livello": "mese", "valore": "gennaio"}),
                         self.s.esegui_query("COMMIT; DROP TABLE ordini"),
                         self.s.descrivi_tabella("sqlite_master"),
                         self.s.leggi_pagina("pagina-inesistente"),
                         self.s.leggi_pagina(RESI, "tabelle")):
            self.assertEqual(list(risposta), ["errore"])
        self.assertEqual(len(self.s.descrivi_tabella("resi")["colonne"]), 6)

    def test_nomi_e_periodi_vengono_convalidati(self):
        giugno = _mese("2026-06")
        atteso = self.s.risolvi(RESI, "numero_resi", giugno, _area("Emilia-Romagna"))
        self.assertEqual(atteso["esito"], "testo")
        # un nome scritto in modo diverso viene ricondotto a quello registrato, senza cambiare l'esito
        for scritto in ("emilia-romagna", "Emilia Romagna", " EMILIA-ROMAGNA "):
            self.assertEqual(self.s.risolvi(RESI, "numero_resi", giugno, _area(scritto)), atteso)
        per_categoria = self.s.risolvi(RESI, "numero_resi", giugno, None, {"livello": "categoria", "valore": "casa"})
        self.assertEqual(per_categoria, self.s.risolvi(RESI, "numero_resi", giugno, None,
                                                       {"livello": "categoria", "valore": "Casa"}))
        self.assertGreater(per_categoria["valore"], 0)
        self.assertEqual(self.s.risolvi(RESI, "numero_resi", {"livello": "trimestre", "valore": "2026-q2"}),
                         self.s.risolvi(RESI, "numero_resi", {"livello": "trimestre", "valore": "2026-T2"}))
        # un nome che non esiste, un periodo malformato o non ancora cominciato danno un errore, non uno zero
        inesistente = self.s.risolvi(RESI, "numero_resi", giugno, _area("Toscana"))
        self.assertEqual(list(inesistente), ["errore"])
        for area in C.AREE:
            self.assertIn(area, inesistente["errore"])
        for risposta in (self.s.risolvi(RESI, "numero_resi", giugno, {"livello": "punto_vendita", "valore": "Centro"}),
                         self.s.risolvi(RESI, "numero_resi", giugno, None, {"livello": "articolo", "valore": "Trapano"}),
                         self.s.risolvi(RESI, "numero_resi", _mese("giugno 2026")),
                         self.s.risolvi(RESI, "numero_resi", {"livello": "giorno", "valore": "2026-02-30"}),
                         self.s.risolvi(RESI, "numero_resi", {"livello": "anno", "valore": ""}),
                         self.s.risolvi(RESI, "numero_resi", _mese("2027-03"))):
            self.assertEqual(list(risposta), ["errore"])
        self.assertIn(C.DATA_DOMANDE.isoformat(), self.s.risolvi(RESI, "numero_resi", _mese("2027-03"))["errore"])
        # il mese in corso e' ammesso: il valore arriva dal database, con la data a cui e' aggiornato
        in_corso = self.s.risolvi(RESI, "numero_resi", _mese(C.DATA_DOMANDE.strftime("%Y-%m")))
        self.assertEqual((in_corso["fonte"], in_corso["al"]), ("database", C.DATA_DOMANDE.isoformat()))

    def test_leggi_pagina_separa_contratto_prosa_e_tabelle(self):
        frontmatter = self.s.leggi_pagina(RESI, "frontmatter")["testo"]
        prosa = self.s.leggi_pagina(RESI, "prosa")["testo"]
        completa = self.s.leggi_pagina(RESI)["testo"]
        self.assertIn("contratto:", frontmatter)
        self.assertNotIn("Dati di sintesi", frontmatter)
        self.assertIn("lotto difettoso", prosa)
        self.assertNotIn("vista:", prosa)
        self.assertNotIn("contratto:", prosa)
        self.assertIn("vista: numero_resi", completa)
        self.assertLess(len(frontmatter) + len(prosa), len(completa))

    def test_ogni_decisione_viene_registrata(self):
        self.s.risolvi(RESI, "numero_resi", _mese("2026-01"), _area("Veneto"))
        self.s.esegui_query("SELECT COUNT(*) FROM resi WHERE motivo = 'difettoso' AND data_reso >= '2026-09-01'")
        self.s.esegui_query("SELECT COUNT(*) FROM resi WHERE motivo = 'ripensamento' AND data_reso >= '2026-08-01'")
        self.s.esegui_query("SELECT * FROM clienti")
        with open(self.registro, encoding="utf-8") as f:
            voci = [json.loads(riga) for riga in f]
        self.assertEqual([v["esito"]["livello"] for v in voci], [1, 3, 3, 3])
        self.assertEqual([v["esito"]["esito"] for v in voci], ["testo", "dati", "dati", "errore"])
        riepilogo = lint.esegui(P["wiki"][2], WIKI_V2, P["db_t1"], self.registro)["registro_decisioni"]
        self.assertEqual(riepilogo["livelli"], {"1": 1, "3": 3})
        # le due query sui motivi hanno la stessa forma: sono candidate a diventare una misura
        self.assertEqual(riepilogo["terzo_livello"][0]["richieste"], 2)

    def test_gli_strumenti_danno_gli_stessi_esiti_della_valutazione(self):
        testi = esegui.testi_per_costi(_TMP.name, P["db_t1"])
        righe, _ = configurazioni.esegui("proposta_v2", P["domande"], P["wiki"], P["db_t1"], P["dati"],
                                         C.DATA_DOMANDE, testi)
        confrontate = 0
        for d, riga in zip(P["domande"], righe):
            r = d["richiesta"]
            if r["intento"] in ("dato", "ibrido"):
                sel = r["selezioni"]
                risposta = self.s.risolvi(r["pagina"], r["misura"], sel["tempo"], sel["luogo"], sel["prodotto"])
                if riga["esito"] == "chiarimento":
                    self.assertEqual(risposta["esito"], "chiarimento")
                else:
                    self.assertEqual((risposta["valore"], risposta["livello"]), (riga["valore"], riga["livello"]))
                confrontate += 1
            elif r["intento"] == "fuori_classe":
                sql = costi._sql_con_valori(r["sql_libero"], r["parametri_sql"])
                self.assertEqual(self.s.esegui_query(sql)["righe"][0][0], riga["vero"])
                confrontate += 1
        self.assertEqual(confrontate, len(P["domande"]) - 20)


class TestLint(unittest.TestCase):
    def test_celle_da_ricompilare(self):
        dopo = lint.esegui(P["wiki"][2], WIKI_V2, P["db_t1"])
        self.assertEqual(dopo["celle_verificate"], 180)
        self.assertEqual({(c["misura"], c["mese"]) for c in dopo["celle_da_ricompilare"]},
                         {("fatturato", "2026-08"), ("fatturato", "2026-09")})
        self.assertEqual(dopo["violazioni_consolidamento"], [])
        # eta' del mese alla compilazione: 31 giorni per settembre, 61 per agosto
        self.assertEqual({c["eta_giorni"] for c in dopo["celle_da_ricompilare"]}, {31, 61})
        alla_compilazione = lint.esegui(P["wiki"][2], WIKI_V2, P["db_t0"])
        self.assertEqual(alla_compilazione["celle_da_ricompilare"], [])

    def test_definizione_della_misura_e_query_verificata_devono_coincidere(self):
        self.assertEqual(lint.esegui(P["wiki"][2], WIKI_V2, P["db_t1"])["definizioni_discordanti"], [])

        def raddoppia(c):
            c["misure"]["numero_resi"]["espressione"] = "COUNT(*) * 2"

        rapporto = lint.esegui(_pagine_modificate(RESI, raddoppia), WIKI_V2, P["db_t1"])
        self.assertEqual([(d["pagina"], d["misura"]) for d in rapporto["definizioni_discordanti"]],
                         [(RESI, "numero_resi")])

        def colonna_inesistente(c):
            c["misure"]["numero_resi"]["espressione"] = "SUM(resi.colonna_inesistente)"

        rapporto = lint.esegui(_pagine_modificate(RESI, colonna_inesistente), WIKI_V2, P["db_t1"])
        self.assertTrue(any(r["riferimento"].startswith("definizione di numero_resi")
                            for r in rapporto["riferimenti_mancanti"]))

    def test_riferimenti_mancanti(self):
        def rompi(c):
            c["registro_modifiche"] = "registro_inesistente"
            c["tabelle"]["resi"]["inserimento"] = "resi.inserito_il"
            c["misure"]["numero_resi"]["tempo"] = "resi.data_inesistente"
            c["viste_testo"][0]["query"] = "inesistente.sql"

        rapporto = lint.esegui(_pagine_modificate(RESI, rompi), WIKI_V2, P["db_t1"])
        mancanti = {r["riferimento"] for r in rapporto["riferimenti_mancanti"]
                    if not r["riferimento"].startswith("definizione di")}
        self.assertEqual(mancanti, {"registro_inesistente", "resi.inserito_il", "resi.data_inesistente",
                                    "query/inesistente.sql"})

    def test_contratto_non_valido(self):
        def rompi(c):
            del c["grana"]

        rapporto = lint.esegui(_pagine_modificate(RESI, rompi), WIKI_V2, P["db_t1"])
        self.assertEqual([e["pagina"] for e in rapporto["errori_contratto"]], [RESI])

    def test_tabella_che_nessun_contratto_raggiunge(self):
        db = _copia_db("con_tabella_in_piu.sqlite")
        conn = sqlite3.connect(db)
        conn.execute("CREATE TABLE clienti (id INTEGER PRIMARY KEY, nome TEXT)")
        conn.commit()
        conn.close()
        self.assertEqual(lint.esegui(P["wiki"][2], WIKI_V2, db)["tabelle_non_coperte"], ["clienti"])
        s = strumenti.Strumenti(WIKI_V2, db, oggi=C.DATA_DOMANDE)
        self.assertIn("errore", s.esegui_query("SELECT COUNT(*) FROM clienti"))

    def test_vista_che_inizia_prima_della_copertura(self):
        def anticipa(c):
            c["viste_testo"][0]["periodo"]["dal"] = "2023-10"

        rapporto = lint.esegui(_pagine_modificate(RESI, anticipa), WIKI_V2, P["db_t1"])
        self.assertEqual(len(rapporto["viste_fuori_copertura"]), 1)


class TestValutazione(unittest.TestCase):
    def test_le_domande_sono_tutte_diverse(self):
        testi = [d["testo"] for d in P["domande"]]
        self.assertEqual(len(testi), 225)
        self.assertEqual(len(set(testi)), len(testi))
        richieste = [json.dumps(d["richiesta"], sort_keys=True) for d in P["domande"]
                     if d["richiesta"]["intento"] != "concetto"]
        self.assertEqual(len(set(richieste)), len(richieste))

    def test_le_discese_evitate_sono_le_risposte_dal_testo(self):
        riepiloghi = {n: {"risposte_livello_1": 67, "query_controllo": 90, "letture_registri": 0}
                      for n in ("proposta_v2", "v2_per_domanda", "v2_per_domanda_senza_consolidamento",
                                "proposta_v1")}
        self.assertAlmostEqual(sensibilita.convenienza(riepiloghi)["proposta_v1"]["soglia"], 67 / 90)


    def test_ultimo_mese_chiuso_calcolato_in_modo_indipendente(self):
        self.assertEqual(verita.ultimo_mese_chiuso(date(2027, 1, 3)), "2026-12")
        for giorno in (date(2026, 11, 20), date(2027, 1, 3), date(2026, 3, 31)):
            self.assertEqual(verita.ultimo_mese_chiuso(giorno), risolutore.ultimo_mese_chiuso(giorno))

    def test_esposizione_applicata_alle_sole_risposte_corrette(self):
        nomi = ("solo_database", "router", "wiki_discesa_sempre", "proposta_v1", "proposta_v2")
        righe = [{"configurazione": n, "livello": livello, "risposta_corretta": corretta}
                 for n in nomi for livello, corretta in (("3", "True"), ("3", "False"), ("1", "True"), ("", "True"))]
        meta = [x for x in sensibilita.esposizione(righe) if x["errore_sql"] == 0.5][0]
        self.assertAlmostEqual(meta["solo_database"], (0.5 + 0 + 1 + 1) / 4)

    def test_solo_database_non_ha_una_fonte_per_le_domande_concettuali(self):
        testi = esegui.testi_per_costi(_TMP.name, P["db_t1"])
        righe, _ = configurazioni.esegui("solo_database", P["domande"], P["wiki"], P["db_t1"], P["dati"],
                                         C.DATA_DOMANDE, testi)
        r = configurazioni.riepilogo(righe)
        self.assertEqual((r["senza_fonte"], r["discese_superflue"], r["query_complete"]), (20, 101, 190))


class TestCompilazione(unittest.TestCase):
    def test_data_di_compilazione_letta_dal_registro_dei_caricamenti(self):
        conn = sqlite3.connect(P["db_t0"])
        self.assertEqual(compila_wiki.data_ultimo_caricamento(conn), C.DATA_COMPILAZIONE.isoformat())
        conn.close()
        for pagina in (RESI, VENDITE):
            for vista in P["wiki"][2][pagina].frontmatter["contratto"]["viste_testo"]:
                self.assertEqual(vista["compilata_il"], C.DATA_COMPILAZIONE.isoformat())


class TestProtocollo(unittest.TestCase):
    def test_valori_scritti_giudicati_alla_precisione_con_cui_sono_scritti(self):
        vero = 0.0730769
        self.assertTrue(protocollo_llm.coincide_scritto("0.0731", vero))
        self.assertFalse(protocollo_llm.coincide_scritto("0.073", vero))   # meno di quattro cifre decimali
        self.assertFalse(protocollo_llm.coincide_scritto("0.0740", vero))
        self.assertTrue(protocollo_llm.coincide_scritto("96468.27", 96468.27))
        self.assertFalse(protocollo_llm.coincide_scritto("96468.3", 96468.27))
        self.assertTrue(protocollo_llm.coincide_scritto("18", 18))
        self.assertFalse(protocollo_llm.coincide_scritto("17", 18))
        self.assertFalse(protocollo_llm.coincide_scritto("molti", 18))

    def test_periodo_scelto_dal_modello_e_dichiarato(self):
        d = next(x for x in P["domande"] if x["categoria"] == "H" and x["richiesta"]["misura"] == "numero_resi")
        p = dict(P, schema=SCHEMA)
        vero = P["dati"].valore("numero_resi", dict(d["richiesta"]["selezioni"], tempo=_mese("2026-09")))
        base = {"azione": "testo", "valore": str(vero), "sql": "", "domanda": ""}
        e = _esecutore()
        dichiarato = protocollo_llm.valuta("libera", d, dict(base, periodo_assunto_livello="mese",
                                                             periodo_assunto_valore="2026-09"), p, None, e)
        taciuto = protocollo_llm.valuta("libera", d, dict(base, periodo_assunto_livello="nessuno",
                                                          periodo_assunto_valore=""), p, None, e)
        e.chiudi()
        self.assertTrue(dichiarato["decisione_corretta"] and dichiarato["risposta_corretta"])
        self.assertFalse(taciuto["decisione_corretta"] or taciuto["risposta_corretta"])

    def test_la_prova_con_il_fornitore_di_riferimento_riproduce_la_valutazione(self):
        p = dict(P, schema=SCHEMA)
        testi = esegui.testi_per_costi(_TMP.name, P["db_t1"])
        fornitore = protocollo_llm.Riferimento(p)
        completo = esecutore_sql.Esecutore(P["db_t1"], configurazioni.tabelle_database(P["db_t1"]))
        corrette = {"libera": 0, "sql": 0}
        for passo in corrette:
            for d in P["domande"]:
                sistema, utente, schema = protocollo_llm.prompt(passo, d, p, testi)
                uscita, _ = fornitore.chiama(passo, "riferimento", sistema, utente, schema, d)
                corrette[passo] += protocollo_llm.valuta(passo, d, uscita, p, None, completo)["risposta_corretta"]
        completo.chiudi()
        self.assertEqual(corrette, {"libera": 225, "sql": 190})


if __name__ == "__main__":
    unittest.main()

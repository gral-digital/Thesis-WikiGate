---
titolo: Resi e rimborsi
tipo: pagina_con_dati
compilata_il: 2026-10-31
fonti: [procedura-operativa-PR-07.pdf, verbale-direzione-commerciale-2026-10-14.md]
contratto:
  versione: 2
  tabelle:
    resi: {tempo: resi.data_reso, inserimento: resi.registrato_il}
    ordini:
      tempo: ordini.data_consegna
      inserimento: ordini.registrato_il
      modifica: ordini.aggiornato_il
  registro_modifiche: registro_modifiche
  grana: {tempo: giorno, luogo: punto_vendita, prodotto: articolo}
  copertura: {dal: 2024-01-01, aggiornamento: giornaliero}
  consolidamento_giorni: 120
  misure:
    numero_resi:
      tipo: flusso
      tabella: resi
      espressione: COUNT(*)
      tempo: resi.data_reso
      dipende_da:
        - resi.data_reso
        - resi.ordine_id
        - ordini.punto_vendita_id
        - punti_vendita.area_id
    numero_ordini:
      tipo: flusso
      tabella: ordini
      espressione: COUNT(*)
      tempo: ordini.data_consegna
      dipende_da: [ordini.data_consegna, ordini.punto_vendita_id, punti_vendita.area_id]
    tasso_reso: {tipo: rapporto, numeratore: numero_resi, denominatore: numero_ordini}
  parametri_richiesti:
    - {nome: periodo}
  viste_testo:
    - misura: numero_resi
      livelli: {tempo: mese, luogo: area}
      periodo: {dal: 2025-10, al: 2026-09}
      compilata_il: 2026-10-31
      query: numero_resi_per_mese_e_area.sql
    - misura: numero_ordini
      livelli: {tempo: mese, luogo: area}
      periodo: {dal: 2025-10, al: 2026-09}
      compilata_il: 2026-10-31
      query: numero_ordini_per_mese_e_area.sql
  non_usare_quando:
    - definizione del tasso di reso
    - procedura di rimborso
    - cause note di un aumento dei resi
  usare_quando: [elenchi di resi, resi per motivo, confronti tra singoli articoli]
  query_verificate: [numero_resi_per_mese_e_area.sql, numero_ordini_per_mese_e_area.sql]
---

# Resi e rimborsi

Andamento dei resi per area. Le regole sono descritte in [[politica-di-reso]], le definizioni degli indicatori in [[glossario-indicatori]].

## Che cosa riporta la pagina

Le tabelle in fondo alla pagina riportano, per ciascun mese e per ciascuna area, il numero di resi e il numero di ordini consegnati, dai quali si ricava il tasso di reso. Per periodi, aree o dettagli diversi da quelli delle tabelle occorre interrogare i dati.

## Andamento e interpretazione

Il tasso di reso è rimasto stabile per la maggior parte del periodo, con differenze contenute tra le aree. I resi seguono gli ordini con circa due settimane di ritardo: dopo il picco di vendite di dicembre i resi aumentano a gennaio, senza che il tasso cambi in modo significativo.

L'elettronica è la categoria con il tasso di reso più alto, soprattutto per il motivo «difettoso»; il dettaglio per categoria non è riportato nelle tabelle.

A settembre 2026 il tasso di reso del Lazio è salito in modo evidente rispetto ai mesi precedenti. La causa è un lotto difettoso di articoli di elettronica consegnato nell'area all'inizio del mese: il fornitore ha riconosciuto il difetto e la sostituzione del lotto è stata concordata nella riunione della direzione commerciale del 14 ottobre 2026. L'aumento non riguarda le altre aree.

## Avvertenze

I resi possono essere registrati in ritardo rispetto alla data in cui sono avvenuti: i valori degli ultimi mesi possono quindi aumentare dopo la compilazione della pagina.

## Dati di sintesi

Valori calcolati sui dati registrati entro il 2026-10-31.

### Numero di resi per mese e area

<!-- vista: numero_resi -->
| Mese | Lombardia | Piemonte | Veneto | Emilia-Romagna | Lazio |
|---|---:|---:|---:|---:|---:|
| 2025-10 | 27 | 19 | 16 | 21 | 17 |
| 2025-11 | 33 | 25 | 24 | 22 | 21 |
| 2025-12 | 34 | 21 | 20 | 28 | 24 |
| 2026-01 | 26 | 17 | 16 | 25 | 18 |
| 2026-02 | 23 | 21 | 13 | 18 | 12 |
| 2026-03 | 26 | 11 | 21 | 15 | 21 |
| 2026-04 | 30 | 9 | 17 | 23 | 15 |
| 2026-05 | 30 | 16 | 15 | 19 | 20 |
| 2026-06 | 25 | 20 | 18 | 20 | 17 |
| 2026-07 | 29 | 8 | 16 | 18 | 13 |
| 2026-08 | 24 | 15 | 21 | 27 | 8 |
| 2026-09 | 18 | 23 | 16 | 18 | 19 |

### Numero di ordini consegnati per mese e area

<!-- vista: numero_ordini -->
| Mese | Lombardia | Piemonte | Veneto | Emilia-Romagna | Lazio |
|---|---:|---:|---:|---:|---:|
| 2025-10 | 466 | 285 | 306 | 298 | 243 |
| 2025-11 | 422 | 249 | 337 | 307 | 266 |
| 2025-12 | 491 | 336 | 376 | 383 | 319 |
| 2026-01 | 347 | 259 | 263 | 264 | 232 |
| 2026-02 | 303 | 213 | 226 | 238 | 184 |
| 2026-03 | 401 | 267 | 296 | 290 | 260 |
| 2026-04 | 430 | 275 | 290 | 253 | 221 |
| 2026-05 | 449 | 288 | 307 | 317 | 245 |
| 2026-06 | 396 | 274 | 327 | 281 | 256 |
| 2026-07 | 439 | 251 | 300 | 298 | 237 |
| 2026-08 | 329 | 222 | 241 | 277 | 171 |
| 2026-09 | 449 | 302 | 329 | 298 | 260 |

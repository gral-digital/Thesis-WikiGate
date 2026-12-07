---
pagina: Resi e rimborsi
tipo: pagina_con_dati
compilata_il: 2026-10-31
viste_testo:
  - misura: tasso_reso
    livelli: {tempo: mese, luogo: area}
    periodo: "2025-10 / 2026-09"
    unita: percento
    decimali: 1
  - misura: numero_resi
    livelli: {tempo: mese, luogo: area}
    periodo: "2025-10 / 2026-09"
    unita: unita
    decimali: 0
dati:
  tabelle: [resi, ordini]
  grana: {tempo: giorno, luogo: punto_vendita, prodotto: articolo}
  copertura: "dal 2024-01-01, aggiornata ogni notte"
  colonna_modifica: [resi.registrato_il, ordini.aggiornato_il]
  misure:
    tasso_reso: {formula: resi / ordini consegnati, sommabile: false}
    numero_resi: {formula: count(*), sommabile: true}
  parametri_richiesti: [periodo]
  usare_quando: [elenchi di resi, singoli prodotti, confronti tra periodi]
  non_usare_quando: [definizione di tasso di reso, procedura di rimborso]
  query_verificate: [numero_resi_per_mese_e_area.sql, numero_ordini_per_mese_e_area.sql]
---

# Resi e rimborsi

Andamento dei resi per area. Le regole sono descritte in [[politica-di-reso]], le definizioni degli indicatori in [[glossario-indicatori]].

## Che cosa riporta la pagina

Le tabelle in fondo alla pagina riportano, per ciascun mese e per ciascuna area, il tasso di reso e il numero di resi. Per periodi, aree o dettagli diversi da quelli delle tabelle occorre interrogare i dati.

## Andamento e interpretazione

Il tasso di reso è rimasto stabile per la maggior parte del periodo, con differenze contenute tra le aree. I resi seguono gli ordini con circa due settimane di ritardo: dopo il picco di vendite di dicembre i resi aumentano a gennaio, senza che il tasso cambi in modo significativo.

L'elettronica è la categoria con il tasso di reso più alto, soprattutto per il motivo «difettoso»; il dettaglio per categoria non è riportato nelle tabelle.

A settembre 2026 il tasso di reso del Lazio è salito in modo evidente rispetto ai mesi precedenti. La causa è un lotto difettoso di articoli di elettronica consegnato nell'area all'inizio del mese: il fornitore ha riconosciuto il difetto e la sostituzione del lotto è stata concordata nella riunione della direzione commerciale del 14 ottobre 2026. L'aumento non riguarda le altre aree.

## Avvertenze

I resi possono essere registrati in ritardo rispetto alla data in cui sono avvenuti: i valori degli ultimi mesi possono quindi aumentare dopo la compilazione della pagina.

## Dati di sintesi

Valori calcolati sui dati registrati entro il 2026-10-31.

### Tasso di reso per mese e area (%)

<!-- vista: tasso_reso -->
| Mese | Lombardia | Piemonte | Veneto | Emilia-Romagna | Lazio |
|---|---:|---:|---:|---:|---:|
| 2025-10 | 5,8% | 6,7% | 5,2% | 7,0% | 7,0% |
| 2025-11 | 7,8% | 10,0% | 7,1% | 7,2% | 7,9% |
| 2025-12 | 6,9% | 6,2% | 5,3% | 7,3% | 7,5% |
| 2026-01 | 7,5% | 6,6% | 6,1% | 9,5% | 7,8% |
| 2026-02 | 7,6% | 9,9% | 5,8% | 7,6% | 6,5% |
| 2026-03 | 6,5% | 4,1% | 7,1% | 5,2% | 8,1% |
| 2026-04 | 7,0% | 3,3% | 5,9% | 9,1% | 6,8% |
| 2026-05 | 6,7% | 5,6% | 4,9% | 6,0% | 8,2% |
| 2026-06 | 6,3% | 7,3% | 5,5% | 7,1% | 6,6% |
| 2026-07 | 6,6% | 3,2% | 5,3% | 6,0% | 5,5% |
| 2026-08 | 7,3% | 6,8% | 8,7% | 9,7% | 4,7% |
| 2026-09 | 4,0% | 7,6% | 4,9% | 6,0% | 7,3% |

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

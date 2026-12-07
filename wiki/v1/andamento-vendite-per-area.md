---
pagina: Andamento vendite per area
tipo: pagina_con_dati
compilata_il: 2026-10-31
viste_testo:
  - misura: fatturato
    livelli: {tempo: mese, luogo: area}
    periodo: "2025-10 / 2026-09"
    unita: migliaia_euro
    decimali: 1
dati:
  tabelle: [ordini]
  grana: {tempo: giorno, luogo: punto_vendita, prodotto: articolo}
  copertura: "dal 2024-01-01, aggiornata ogni notte"
  colonna_modifica: [ordini.aggiornato_il]
  misure:
    fatturato: {formula: somma degli importi degli ordini consegnati, sommabile: true}
  parametri_richiesti: [periodo]
  usare_quando: [elenchi di ordini, singoli prodotti, confronti tra periodi]
  non_usare_quando: [definizione di fatturato, cause della stagionalità]
  query_verificate: [fatturato_per_mese_e_area.sql]
---

# Andamento vendite per area

Fatturato degli ordini consegnati, per area. La definizione di fatturato si trova in [[glossario-indicatori]].

## Che cosa riporta la pagina

La tabella in fondo alla pagina riporta, per ciascun mese e per ciascuna area, il fatturato in migliaia di euro. Per periodi, aree o dettagli diversi da quelli della tabella occorre interrogare i dati.

## Andamento e interpretazione

La Lombardia è l'area con il fatturato più alto, il Lazio quella con il fatturato più basso; le altre tre aree hanno volumi simili tra loro. L'andamento è stagionale: il fatturato scende ad agosto, quando molti punti vendita riducono l'orario, e raggiunge il massimo a dicembre.

Rispetto all'anno precedente il fatturato cresce in tutte le aree, in linea con l'aumento del numero di ordini; lo scontrino medio è rimasto sostanzialmente invariato.

## Avvertenze

Gli importi possono essere rettificati dopo la consegna, per sconti riconosciuti in seguito o per la correzione di errori di prezzo. Le rettifiche vengono registrate fino a circa quattro mesi dopo la consegna e modificano il fatturato di mesi già chiusi.

## Dati di sintesi

Valori calcolati sui dati registrati entro il 2026-10-31.

### Fatturato per mese e area (migliaia di euro)

<!-- vista: fatturato -->
| Mese | Lombardia | Piemonte | Veneto | Emilia-Romagna | Lazio |
|---|---:|---:|---:|---:|---:|
| 2025-10 | 97,5 | 57,3 | 58,1 | 59,2 | 53,1 |
| 2025-11 | 79,2 | 51,4 | 71,5 | 57,3 | 59,9 |
| 2025-12 | 96,0 | 65,5 | 78,8 | 76,5 | 61,5 |
| 2026-01 | 69,0 | 51,2 | 48,1 | 48,0 | 46,3 |
| 2026-02 | 61,4 | 42,4 | 46,9 | 45,9 | 36,8 |
| 2026-03 | 81,1 | 50,8 | 63,6 | 57,7 | 49,7 |
| 2026-04 | 82,2 | 51,1 | 53,2 | 47,3 | 41,7 |
| 2026-05 | 91,1 | 51,7 | 57,6 | 59,6 | 52,7 |
| 2026-06 | 79,5 | 53,0 | 59,7 | 54,3 | 50,2 |
| 2026-07 | 87,2 | 47,0 | 55,2 | 56,5 | 51,4 |
| 2026-08 | 65,1 | 46,1 | 53,3 | 52,7 | 35,1 |
| 2026-09 | 96,6 | 58,5 | 63,4 | 60,1 | 48,7 |

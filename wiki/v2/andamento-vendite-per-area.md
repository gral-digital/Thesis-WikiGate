---
titolo: Andamento vendite per area
tipo: pagina_con_dati
compilata_il: 2026-10-31
fonti: [verbale-direzione-commerciale-2026-10-14.md]
contratto:
  versione: 2
  tabelle:
    ordini:
      tempo: ordini.data_consegna
      inserimento: ordini.registrato_il
      modifica: ordini.aggiornato_il
  registro_modifiche: registro_modifiche
  grana: {tempo: giorno, luogo: punto_vendita, prodotto: articolo}
  copertura: {dal: 2024-01-01, aggiornamento: giornaliero}
  consolidamento_giorni: 120
  misure:
    fatturato:
      tipo: flusso
      tabella: ordini
      espressione: "ROUND(SUM(ordini.importo), 2)"
      tempo: ordini.data_consegna
      dipende_da:
        - ordini.importo
        - ordini.data_consegna
        - ordini.punto_vendita_id
        - punti_vendita.area_id
  parametri_richiesti:
    - {nome: periodo, predefinito: ultimo_mese_chiuso}
  viste_testo:
    - misura: fatturato
      livelli: {tempo: mese, luogo: area}
      periodo: {dal: 2025-10, al: 2026-09}
      compilata_il: 2026-10-31
      query: fatturato_per_mese_e_area.sql
  non_usare_quando: [definizione di fatturato, cause della stagionalità]
  usare_quando: [elenchi di ordini, ordini sopra una soglia di importo]
  query_verificate: [fatturato_per_mese_e_area.sql]
---

# Andamento vendite per area

Fatturato degli ordini consegnati, per area. La definizione di fatturato si trova in [[glossario-indicatori]].

## Che cosa riporta la pagina

La tabella in fondo alla pagina riporta, per ciascun mese e per ciascuna area, il fatturato in euro. Per periodi, aree o dettagli diversi da quelli della tabella occorre interrogare i dati.

## Andamento e interpretazione

La Lombardia è l'area con il fatturato più alto, il Lazio quella con il fatturato più basso; le altre tre aree hanno volumi simili tra loro. L'andamento è stagionale: il fatturato scende ad agosto, quando molti punti vendita riducono l'orario, e raggiunge il massimo a dicembre.

Rispetto all'anno precedente il fatturato cresce in tutte le aree, in linea con l'aumento del numero di ordini; lo scontrino medio è rimasto sostanzialmente invariato.

## Avvertenze

Gli importi possono essere rettificati dopo la consegna, per sconti riconosciuti in seguito o per la correzione di errori di prezzo. Le rettifiche vengono registrate fino a circa quattro mesi dopo la consegna e modificano il fatturato di mesi già chiusi.

## Dati di sintesi

Valori calcolati sui dati registrati entro il 2026-10-31.

### Fatturato per mese e area (euro)

<!-- vista: fatturato -->
| Mese | Lombardia | Piemonte | Veneto | Emilia-Romagna | Lazio |
|---|---:|---:|---:|---:|---:|
| 2025-10 | 97.457,09 | 57.330,29 | 58.134,42 | 59.174,46 | 53.051,89 |
| 2025-11 | 79.162,67 | 51.387,69 | 71.457,92 | 57.338,51 | 59.900,52 |
| 2025-12 | 96.023,69 | 65.454,57 | 78.782,93 | 76.545,39 | 61.535,08 |
| 2026-01 | 69.009,84 | 51.247,36 | 48.123,93 | 47.992,79 | 46.295,86 |
| 2026-02 | 61.386,41 | 42.406,66 | 46.898,55 | 45.864,54 | 36.819,28 |
| 2026-03 | 81.074,06 | 50.827,85 | 63.573,50 | 57.725,29 | 49.738,89 |
| 2026-04 | 82.239,16 | 51.079,55 | 53.171,12 | 47.293,37 | 41.725,00 |
| 2026-05 | 91.062,62 | 51.728,37 | 57.601,17 | 59.644,92 | 52.664,45 |
| 2026-06 | 79.470,37 | 52.978,38 | 59.658,37 | 54.310,08 | 50.180,84 |
| 2026-07 | 87.209,57 | 47.003,24 | 55.222,65 | 56.523,86 | 51.382,16 |
| 2026-08 | 65.089,89 | 46.084,65 | 53.264,53 | 52.678,59 | 35.113,72 |
| 2026-09 | 96.633,25 | 58.462,64 | 63.407,33 | 60.081,05 | 48.656,68 |

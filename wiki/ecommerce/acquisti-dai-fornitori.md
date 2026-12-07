---
titolo: Acquisti dai fornitori
tipo: pagina_con_dati
compilata_il: 2026-10-31
fonti: [magazzino-ordini-fornitori.csv]
contratto:
  versione: 2
  tabelle:
    wms_ordini_fornitore:
      tempo: wms_ordini_fornitore.data_ordine
      inserimento: wms_ordini_fornitore.registrato_il
      modifica: wms_ordini_fornitore.aggiornato_il
  registro_modifiche: registro_modifiche
  grana: {tempo: giorno, luogo: tutti_i_mercati, prodotto: variante}
  copertura: {dal: 2024-01-01, aggiornamento: giornaliero}
  consolidamento_giorni: 75
  misure:
    pezzi_ordinati:
      tipo: flusso
      descrizione: "Pezzi ordinati ai fornitori, per data dell'ordine"
      tabella: wms_ordini_fornitore
      espressione: "COALESCE(SUM(wms_ordini_fornitore.quantita), 0)"
      tempo: wms_ordini_fornitore.data_ordine
      dipende_da:
        - wms_ordini_fornitore.data_ordine
        - wms_ordini_fornitore.sku
        - wms_ordini_fornitore.quantita
    importo_ordini_fornitore:
      tipo: flusso
      descrizione: "Importo degli ordini ai fornitori al netto delle note di credito, per data dell'ordine"
      tabella: wms_ordini_fornitore
      espressione: "ROUND(COALESCE(SUM(wms_ordini_fornitore.importo), 0), 2)"
      tempo: wms_ordini_fornitore.data_ordine
      dipende_da:
        - wms_ordini_fornitore.data_ordine
        - wms_ordini_fornitore.sku
        - wms_ordini_fornitore.importo
    numero_ordini_fornitore:
      tipo: flusso
      descrizione: "Ordini emessi verso i fornitori, per data dell'ordine"
      tabella: wms_ordini_fornitore
      espressione: COUNT(*)
      tempo: wms_ordini_fornitore.data_ordine
      dipende_da: [wms_ordini_fornitore.data_ordine, wms_ordini_fornitore.sku]
    costo_medio_per_pezzo:
      tipo: rapporto
      descrizione: Importo degli ordini ai fornitori diviso per i pezzi ordinati
      numeratore: importo_ordini_fornitore
      denominatore: pezzi_ordinati
  parametri_richiesti:
    - {nome: periodo, predefinito: ultimo_mese_chiuso}
  viste_testo:
    - misura: pezzi_ordinati
      livelli: {tempo: mese, luogo: tutti_i_mercati}
      periodo: {dal: 2025-10, al: 2026-09}
      compilata_il: 2026-10-31
      query: pezzi_ordinati_per_mese.sql
    - misura: importo_ordini_fornitore
      livelli: {tempo: mese, luogo: tutti_i_mercati}
      periodo: {dal: 2025-10, al: 2026-09}
      compilata_il: 2026-10-31
      query: importo_ordini_fornitore_per_mese.sql
    - misura: numero_ordini_fornitore
      livelli: {tempo: mese, luogo: tutti_i_mercati}
      periodo: {dal: 2025-10, al: 2026-09}
      compilata_il: 2026-10-31
      query: numero_ordini_fornitore_per_mese.sql
  non_usare_quando:
    - tempi di consegna dei fornitori
    - regole di riordino
    - controllo di qualità
  usare_quando:
    - ordini per fornitore
    - ordini arrivati in ritardo
    - merce non ancora arrivata
    - elenchi di ordini
  query_verificate:
    - pezzi_ordinati_per_mese.sql
    - importo_ordini_fornitore_per_mese.sql
    - numero_ordini_fornitore_per_mese.sql
---

# Acquisti dai fornitori

Ordini emessi verso i fornitori. I fornitori sono descritti in [[fornitori-e-produzione]], le regole in [[politica-di-riordino]].

## Che cosa riporta la pagina

Le tabelle in fondo alla pagina riportano, per ciascun mese, i pezzi ordinati, l'importo degli ordini e il loro numero, da cui si ricava il costo medio per pezzo. Gli ordini ai fornitori non hanno un mercato. Per un fornitore, una categoria o un prodotto occorre interrogare i dati.

## Andamento e interpretazione

In un anno l'importo degli ordini ai fornitori è circa un terzo del fatturato. Gli ordini si concentrano tra ottobre e dicembre, quando la scorta minima viene alzata in vista del Black Friday e di dicembre e si riassortiscono felpe e giacche, che costano di più.

Circa un ordine su sette arriva dopo la data prevista.

## Avvertenze

L'importo di un ordine può diminuire dopo l'arrivo della merce: quando la consegna è incompleta o non conforme il fornitore emette una nota di credito, registrata entro venti giorni dall'arrivo.

## Dati di sintesi

Valori calcolati sui dati registrati entro il 2026-10-31.

### Pezzi ordinati ai fornitori per mese

<!-- vista: pezzi_ordinati -->
| Mese | Totale |
|---|---:|
| 2025-10 | 4530 |
| 2025-11 | 3970 |
| 2025-12 | 4470 |
| 2026-01 | 3410 |
| 2026-02 | 2410 |
| 2026-03 | 2470 |
| 2026-04 | 3010 |
| 2026-05 | 4090 |
| 2026-06 | 3830 |
| 2026-07 | 3950 |
| 2026-08 | 3570 |
| 2026-09 | 2490 |

### Importo degli ordini ai fornitori per mese (euro)

<!-- vista: importo_ordini_fornitore -->
| Mese | Totale |
|---|---:|
| 2025-10 | 132.759,39 |
| 2025-11 | 100.648,98 |
| 2025-12 | 138.061,05 |
| 2026-01 | 82.252,15 |
| 2026-02 | 52.288,88 |
| 2026-03 | 52.890,86 |
| 2026-04 | 49.428,09 |
| 2026-05 | 68.585,09 |
| 2026-06 | 62.089,03 |
| 2026-07 | 77.101,55 |
| 2026-08 | 81.965,91 |
| 2026-09 | 77.254,92 |

### Numero di ordini ai fornitori per mese

<!-- vista: numero_ordini_fornitore -->
| Mese | Totale |
|---|---:|
| 2025-10 | 99 |
| 2025-11 | 74 |
| 2025-12 | 68 |
| 2026-01 | 48 |
| 2026-02 | 41 |
| 2026-03 | 38 |
| 2026-04 | 44 |
| 2026-05 | 50 |
| 2026-06 | 40 |
| 2026-07 | 62 |
| 2026-08 | 48 |
| 2026-09 | 51 |

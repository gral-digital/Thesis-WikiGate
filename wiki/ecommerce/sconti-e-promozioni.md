---
titolo: Sconti e promozioni
tipo: pagina_con_dati
compilata_il: 2026-10-31
fonti: [shopify-ordini.csv, calendario-promozionale-2026.xlsx]
contratto:
  versione: 2
  tabelle:
    shopify_orders:
      tempo: shopify_orders.created_at
      inserimento: shopify_orders.registrato_il
      modifica: shopify_orders.aggiornato_il
  registro_modifiche: registro_modifiche
  grana: {tempo: giorno, luogo: paese, prodotto: tutti_i_prodotti}
  copertura: {dal: 2024-01-01, aggiornamento: giornaliero}
  consolidamento_giorni: 90
  misure:
    numero_ordini:
      tipo: flusso
      descrizione: "Ordini non annullati, per giorno di creazione e paese di spedizione"
      tabella: shopify_orders
      espressione: "COALESCE(SUM(CASE WHEN shopify_orders.cancelled_at IS NULL THEN 1 ELSE 0 END), 0)"
      tempo: shopify_orders.created_at
      dipende_da:
        - shopify_orders.created_at
        - shopify_orders.shipping_country_code
        - shopify_market_regions.market_id
        - shopify_orders.cancelled_at
    ordini_con_sconto:
      tipo: flusso
      descrizione: Ordini non annullati a cui è stato applicato un codice sconto
      tabella: shopify_orders
      espressione: "COALESCE(SUM(CASE WHEN shopify_orders.cancelled_at IS NULL AND shopify_orders.total_discounts > 0 THEN 1 ELSE 0 END), 0)"
      tempo: shopify_orders.created_at
      dipende_da:
        - shopify_orders.created_at
        - shopify_orders.shipping_country_code
        - shopify_market_regions.market_id
        - shopify_orders.cancelled_at
        - shopify_orders.total_discounts
    importo_sconti:
      tipo: flusso
      descrizione: Somma degli sconti applicati agli ordini non annullati
      tabella: shopify_orders
      espressione: "ROUND(COALESCE(SUM(CASE WHEN shopify_orders.cancelled_at IS NULL THEN shopify_orders.total_discounts ELSE 0 END), 0), 2)"
      tempo: shopify_orders.created_at
      dipende_da:
        - shopify_orders.created_at
        - shopify_orders.shipping_country_code
        - shopify_market_regions.market_id
        - shopify_orders.cancelled_at
        - shopify_orders.total_discounts
    quota_ordini_con_sconto:
      tipo: rapporto
      descrizione: Ordini con sconto divisi per il numero di ordini
      numeratore: ordini_con_sconto
      denominatore: numero_ordini
  parametri_richiesti:
    - {nome: periodo}
  viste_testo:
    - misura: ordini_con_sconto
      livelli: {tempo: mese, luogo: mercato}
      periodo: {dal: 2025-10, al: 2026-09}
      compilata_il: 2026-10-31
      query: ordini_con_sconto_per_mese_e_mercato.sql
    - misura: importo_sconti
      livelli: {tempo: mese, luogo: mercato}
      periodo: {dal: 2025-10, al: 2026-09}
      compilata_il: 2026-10-31
      query: importo_sconti_per_mese_e_mercato.sql
    - misura: numero_ordini
      livelli: {tempo: mese, luogo: mercato}
      periodo: {dal: 2025-10, al: 2026-09}
      compilata_il: 2026-10-31
      query: numero_ordini_per_mese_e_mercato.sql
  non_usare_quando:
    - regole dei codici sconto
    - date delle campagne
    - chi può creare un codice
  usare_quando:
    - ordini per codice sconto
    - sconto medio di un codice
    - elenchi di ordini scontati
  query_verificate:
    - ordini_con_sconto_per_mese_e_mercato.sql
    - importo_sconti_per_mese_e_mercato.sql
    - numero_ordini_per_mese_e_mercato.sql
---

# Sconti e promozioni

Uso dei codici sconto, per mercato. Le regole sono in [[codici-sconto]], le date delle campagne in [[calendario-promozionale-2026]].

## Che cosa riporta la pagina

Le tabelle in fondo alla pagina riportano, per ciascun mese e per ciascun mercato, il numero di ordini con uno sconto, l'importo degli sconti e il numero di ordini, da cui si ricava la quota di ordini scontati. Per un singolo codice o per un periodo diverso occorre interrogare i dati.

## Andamento e interpretazione

In un mese senza campagne circa un ordine su quattro usa un codice sconto. Nei mesi dei saldi, gennaio e luglio, gli ordini scontati sono più della metà; a novembre, con la settimana del Black Friday, sono intorno alla metà.

Il codice più usato è WELCOME10, riservato al primo ordine. I codici delle campagne vengono usati soltanto nei giorni della campagna.

## Avvertenze

Lo sconto di un ordine non cambia dopo l'acquisto. Gli ordini annullati non sono contati.

## Dati di sintesi

Valori calcolati sui dati registrati entro il 2026-10-31.

### Ordini con sconto per mese e mercato

<!-- vista: ordini_con_sconto -->
| Mese | Italia | DACH | Francia e Benelux | Iberia | Nord Europa |
|---|---:|---:|---:|---:|---:|
| 2025-10 | 248 | 94 | 75 | 46 | 41 |
| 2025-11 | 694 | 259 | 216 | 124 | 135 |
| 2025-12 | 352 | 162 | 108 | 82 | 79 |
| 2026-01 | 555 | 245 | 212 | 130 | 111 |
| 2026-02 | 175 | 78 | 46 | 35 | 40 |
| 2026-03 | 237 | 83 | 84 | 43 | 41 |
| 2026-04 | 231 | 92 | 84 | 53 | 59 |
| 2026-05 | 268 | 102 | 82 | 56 | 51 |
| 2026-06 | 275 | 109 | 82 | 57 | 44 |
| 2026-07 | 690 | 296 | 234 | 136 | 134 |
| 2026-08 | 215 | 89 | 80 | 48 | 38 |
| 2026-09 | 251 | 96 | 82 | 59 | 36 |

### Importo degli sconti per mese e mercato (euro)

<!-- vista: importo_sconti -->
| Mese | Italia | DACH | Francia e Benelux | Iberia | Nord Europa |
|---|---:|---:|---:|---:|---:|
| 2025-10 | 3.740,14 | 1.280,33 | 1.149,70 | 590,74 | 595,24 |
| 2025-11 | 21.604,53 | 7.471,23 | 6.131,69 | 4.529,26 | 3.848,83 |
| 2025-12 | 6.554,06 | 2.928,17 | 1.996,53 | 1.359,68 | 1.128,58 |
| 2026-01 | 16.824,49 | 8.179,60 | 5.829,51 | 3.582,36 | 2.827,71 |
| 2026-02 | 2.478,87 | 1.127,05 | 509,75 | 533,31 | 594,20 |
| 2026-03 | 2.943,39 | 1.024,99 | 1.163,99 | 554,79 | 449,85 |
| 2026-04 | 2.572,03 | 1.022,47 | 842,08 | 435,77 | 712,83 |
| 2026-05 | 2.654,27 | 1.072,08 | 798,59 | 535,49 | 595,49 |
| 2026-06 | 2.594,23 | 992,96 | 793,99 | 448,09 | 389,29 |
| 2026-07 | 12.678,55 | 5.342,33 | 4.200,60 | 2.450,80 | 2.628,11 |
| 2026-08 | 2.303,14 | 839,55 | 865,55 | 422,73 | 410,80 |
| 2026-09 | 3.294,06 | 1.127,87 | 964,61 | 760,96 | 499,87 |

### Numero di ordini per mese e mercato

<!-- vista: numero_ordini -->
| Mese | Italia | DACH | Francia e Benelux | Iberia | Nord Europa |
|---|---:|---:|---:|---:|---:|
| 2025-10 | 914 | 374 | 300 | 209 | 178 |
| 2025-11 | 1296 | 506 | 416 | 252 | 267 |
| 2025-12 | 1174 | 470 | 365 | 249 | 254 |
| 2026-01 | 1011 | 457 | 374 | 229 | 209 |
| 2026-02 | 738 | 291 | 212 | 141 | 148 |
| 2026-03 | 886 | 424 | 287 | 184 | 162 |
| 2026-04 | 934 | 406 | 286 | 197 | 209 |
| 2026-05 | 1017 | 442 | 350 | 222 | 206 |
| 2026-06 | 1022 | 415 | 331 | 213 | 189 |
| 2026-07 | 1245 | 498 | 411 | 252 | 233 |
| 2026-08 | 822 | 345 | 287 | 191 | 176 |
| 2026-09 | 1013 | 424 | 340 | 204 | 186 |

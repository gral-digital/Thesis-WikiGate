---
titolo: Vendite online
tipo: pagina_con_dati
compilata_il: 2026-10-31
fonti: [shopify-ordini.csv, piano-ecommerce-2026.pdf]
contratto:
  versione: 2
  tabelle:
    shopify_orders:
      tempo: shopify_orders.created_at
      inserimento: shopify_orders.registrato_il
      modifica: shopify_orders.aggiornato_il
    shopify_order_lines:
      tempo: shopify_order_lines.created_at
      inserimento: shopify_order_lines.registrato_il
  registro_modifiche: registro_modifiche
  grana: {tempo: giorno, luogo: paese, prodotto: variante}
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
    fatturato:
      tipo: flusso
      descrizione: "Prezzo dei prodotti ordinati al netto degli sconti, negli ordini non annullati; IVA compresa, spedizione esclusa, rimborsi non sottratti"
      tabella: shopify_order_lines
      espressione: "ROUND(COALESCE(SUM(CASE WHEN shopify_order_lines.order_id NOT IN (SELECT id FROM shopify_orders WHERE cancelled_at IS NOT NULL) THEN shopify_order_lines.price * shopify_order_lines.quantity - shopify_order_lines.total_discount ELSE 0 END), 0), 2)"
      tempo: shopify_order_lines.created_at
      dipende_da:
        - shopify_order_lines.created_at
        - shopify_order_lines.order_id
        - shopify_orders.cancelled_at
        - shopify_orders.shipping_country_code
        - shopify_market_regions.market_id
        - shopify_order_lines.price
        - shopify_order_lines.quantity
        - shopify_order_lines.total_discount
    pezzi_venduti:
      tipo: flusso
      descrizione: Pezzi delle righe degli ordini non annullati
      tabella: shopify_order_lines
      espressione: "COALESCE(SUM(CASE WHEN shopify_order_lines.order_id NOT IN (SELECT id FROM shopify_orders WHERE cancelled_at IS NOT NULL) THEN shopify_order_lines.quantity ELSE 0 END), 0)"
      tempo: shopify_order_lines.created_at
      dipende_da:
        - shopify_order_lines.created_at
        - shopify_order_lines.order_id
        - shopify_orders.cancelled_at
        - shopify_orders.shipping_country_code
        - shopify_market_regions.market_id
        - shopify_order_lines.quantity
    fatturato_netto:
      tipo: flusso
      descrizione: "Fatturato al netto dei rimborsi, cioè il fatturato degli ordini del periodo dopo aver tolto il valore degli articoli rimborsati; attribuito al periodo dell'ordine"
      tabella: shopify_orders
      espressione: "ROUND(COALESCE(SUM(shopify_orders.current_subtotal_price), 0), 2)"
      tempo: shopify_orders.created_at
      dipende_da:
        - shopify_orders.created_at
        - shopify_orders.shipping_country_code
        - shopify_market_regions.market_id
        - shopify_orders.current_subtotal_price
    valore_medio_ordine:
      tipo: rapporto
      descrizione: "Valore medio dell'ordine, cioè il fatturato diviso per il numero di ordini"
      numeratore: fatturato
      denominatore: numero_ordini
    pezzi_per_ordine:
      tipo: rapporto
      descrizione: Pezzi venduti divisi per il numero di ordini
      numeratore: pezzi_venduti
      denominatore: numero_ordini
  parametri_richiesti:
    - {nome: periodo, predefinito: ultimo_mese_chiuso}
  viste_testo:
    - misura: numero_ordini
      livelli: {tempo: mese, luogo: mercato}
      periodo: {dal: 2025-10, al: 2026-09}
      compilata_il: 2026-10-31
      query: numero_ordini_per_mese_e_mercato.sql
    - misura: fatturato
      livelli: {tempo: mese, luogo: mercato}
      periodo: {dal: 2025-10, al: 2026-09}
      compilata_il: 2026-10-31
      query: fatturato_per_mese_e_mercato.sql
    - misura: pezzi_venduti
      livelli: {tempo: mese, luogo: mercato}
      periodo: {dal: 2025-10, al: 2026-09}
      compilata_il: 2026-10-31
      query: pezzi_venduti_per_mese_e_mercato.sql
    - misura: fatturato_netto
      livelli: {tempo: mese, luogo: mercato}
      periodo: {dal: 2025-10, al: 2026-09}
      compilata_il: 2026-10-31
      query: fatturato_netto_per_mese_e_mercato.sql
  non_usare_quando:
    - definizione di fatturato
    - calendario delle promozioni
    - ragioni della stagionalità delle vendite
  usare_quando:
    - prodotti più venduti
    - ordini sopra un importo
    - ordini per metodo di pagamento
    - elenchi di ordini
  query_verificate:
    - numero_ordini_per_mese_e_mercato.sql
    - fatturato_per_mese_e_mercato.sql
    - pezzi_venduti_per_mese_e_mercato.sql
    - fatturato_netto_per_mese_e_mercato.sql
---

# Vendite online

Ordini, fatturato e pezzi venduti del negozio online, per mercato. Le definizioni sono in [[glossario-kpi]], i mercati in [[mercati-e-paesi]], le campagne in [[calendario-promozionale-2026]].

## Che cosa riporta la pagina

Le tabelle in fondo alla pagina riportano, per ciascun mese e per ciascun mercato, il numero di ordini, il fatturato, i pezzi venduti e il fatturato al netto dei rimborsi. Se ne ricavano il valore medio dell'ordine e i pezzi per ordine. Per un singolo paese, per un prodotto o una categoria, o per periodi diversi occorre interrogare i dati.

## Andamento e interpretazione

L'Italia è il mercato principale, con poco meno della metà degli ordini; segue il mercato DACH. Il valore medio dell'ordine è simile in tutti i mercati.

Gli ordini seguono il calendario delle promozioni. I mesi più forti sono novembre e dicembre, per il Black Friday e i regali di fine anno, e luglio, per i saldi estivi; i più deboli sono febbraio e agosto. Nella settimana del Black Friday gli ordini di ogni giorno sono più del doppio di quelli del resto di novembre.

Che cosa si vende cambia con la stagione: le T-shirt soprattutto tra aprile e agosto, felpe e giacche tra ottobre e gennaio. Il dettaglio per categoria non è riportato nelle tabelle.

## Avvertenze

Il fatturato al netto dei rimborsi di un mese diminuisce finché arrivano resi per gli ordini di quel mese: un rimborso arriva in media una ventina di giorni dopo l'ordine e può arrivare dopo due mesi. I valori degli ultimi mesi sono quindi provvisori. Un ordine annullato esce dal numero degli ordini, dal fatturato e dai pezzi venduti.

## Dati di sintesi

Valori calcolati sui dati registrati entro il 2026-10-31.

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

### Fatturato per mese e mercato (euro)

<!-- vista: fatturato -->
| Mese | Italia | DACH | Francia e Benelux | Iberia | Nord Europa |
|---|---:|---:|---:|---:|---:|
| 2025-10 | 128.963,56 | 53.288,47 | 42.153,00 | 29.857,06 | 24.482,96 |
| 2025-11 | 173.220,07 | 66.445,77 | 52.103,51 | 34.106,94 | 36.308,17 |
| 2025-12 | 157.627,54 | 64.327,63 | 47.546,77 | 29.444,32 | 33.491,72 |
| 2026-01 | 136.453,11 | 64.145,20 | 49.549,09 | 28.886,44 | 27.013,69 |
| 2026-02 | 98.146,63 | 39.791,65 | 30.200,75 | 18.867,29 | 20.484,20 |
| 2026-03 | 105.360,81 | 52.139,91 | 35.221,91 | 21.439,71 | 18.702,15 |
| 2026-04 | 93.937,27 | 42.634,13 | 30.377,22 | 18.323,73 | 23.876,87 |
| 2026-05 | 100.493,03 | 43.463,42 | 34.169,81 | 21.383,21 | 20.852,41 |
| 2026-06 | 94.825,97 | 37.935,14 | 31.565,71 | 19.054,31 | 16.862,81 |
| 2026-07 | 104.888,35 | 42.798,27 | 33.548,50 | 21.189,70 | 18.836,59 |
| 2026-08 | 84.982,96 | 35.496,55 | 29.528,55 | 19.262,77 | 18.143,60 |
| 2026-09 | 124.045,44 | 51.083,93 | 41.066,69 | 26.526,24 | 21.869,53 |

### Pezzi venduti per mese e mercato

<!-- vista: pezzi_venduti -->
| Mese | Italia | DACH | Francia e Benelux | Iberia | Nord Europa |
|---|---:|---:|---:|---:|---:|
| 2025-10 | 1613 | 662 | 523 | 372 | 318 |
| 2025-11 | 2304 | 880 | 698 | 438 | 480 |
| 2025-12 | 2034 | 842 | 617 | 410 | 447 |
| 2026-01 | 1824 | 852 | 664 | 412 | 386 |
| 2026-02 | 1295 | 513 | 395 | 244 | 266 |
| 2026-03 | 1508 | 751 | 491 | 305 | 280 |
| 2026-04 | 1557 | 684 | 507 | 305 | 403 |
| 2026-05 | 1827 | 795 | 616 | 413 | 371 |
| 2026-06 | 1798 | 719 | 603 | 376 | 329 |
| 2026-07 | 2181 | 894 | 709 | 445 | 403 |
| 2026-08 | 1439 | 589 | 509 | 345 | 306 |
| 2026-09 | 1755 | 732 | 587 | 378 | 306 |

### Fatturato al netto dei rimborsi per mese dell'ordine e mercato (euro)

<!-- vista: fatturato_netto -->
| Mese | Italia | DACH | Francia e Benelux | Iberia | Nord Europa |
|---|---:|---:|---:|---:|---:|
| 2025-10 | 110.771,60 | 43.125,63 | 36.954,20 | 25.979,06 | 19.717,46 |
| 2025-11 | 149.480,32 | 56.324,68 | 45.095,71 | 30.482,98 | 30.719,57 |
| 2025-12 | 135.961,59 | 51.848,42 | 41.704,79 | 26.876,26 | 28.856,14 |
| 2026-01 | 119.482,09 | 53.350,89 | 41.766,71 | 26.159,16 | 23.591,83 |
| 2026-02 | 85.626,97 | 32.582,98 | 27.022,57 | 17.308,03 | 18.643,61 |
| 2026-03 | 92.975,93 | 43.274,47 | 30.697,90 | 17.994,22 | 16.171,55 |
| 2026-04 | 83.262,65 | 34.127,35 | 26.045,23 | 16.904,50 | 20.267,49 |
| 2026-05 | 89.002,15 | 35.953,92 | 30.166,95 | 19.176,45 | 17.271,11 |
| 2026-06 | 83.281,40 | 31.963,56 | 27.526,92 | 17.721,44 | 15.230,30 |
| 2026-07 | 92.562,77 | 35.012,91 | 29.680,50 | 18.186,76 | 16.525,39 |
| 2026-08 | 74.467,35 | 30.650,10 | 26.034,46 | 16.841,30 | 15.821,10 |
| 2026-09 | 108.216,18 | 36.292,27 | 36.783,97 | 23.465,50 | 18.547,74 |

---
titolo: Resi e rimborsi
tipo: pagina_con_dati
compilata_il: 2026-10-31
fonti: [shopify-rimborsi.csv, procedura-resi.pdf]
contratto:
  versione: 2
  tabelle:
    shopify_refunds:
      tempo: shopify_refunds.created_at
      inserimento: shopify_refunds.registrato_il
    shopify_orders:
      tempo: shopify_orders.created_at
      inserimento: shopify_orders.registrato_il
      modifica: shopify_orders.aggiornato_il
    shopify_refund_lines:
      tempo: shopify_refund_lines.created_at
      inserimento: shopify_refund_lines.registrato_il
  registro_modifiche: registro_modifiche
  grana: {tempo: giorno, luogo: paese, prodotto: tutti_i_prodotti}
  copertura: {dal: 2024-01-01, aggiornamento: giornaliero}
  consolidamento_giorni: 90
  misure:
    numero_rimborsi:
      tipo: flusso
      descrizione: "Rimborsi emessi, per giorno di emissione e paese dell'ordine; compresi quelli per i pacchi smarriti"
      tabella: shopify_refunds
      espressione: COUNT(*)
      tempo: shopify_refunds.created_at
      dipende_da:
        - shopify_refunds.created_at
        - shopify_refunds.order_id
        - shopify_orders.shipping_country_code
        - shopify_market_regions.market_id
    importo_rimborsato:
      tipo: flusso
      descrizione: "Importo restituito ai clienti con i rimborsi emessi, per giorno di emissione"
      tabella: shopify_refunds
      espressione: "ROUND(COALESCE(SUM(shopify_refunds.amount), 0), 2)"
      tempo: shopify_refunds.created_at
      dipende_da:
        - shopify_refunds.created_at
        - shopify_refunds.order_id
        - shopify_orders.shipping_country_code
        - shopify_market_regions.market_id
        - shopify_refunds.amount
    ordini_con_rimborso:
      tipo: flusso
      descrizione: "Ordini per i quali è stato emesso un rimborso, per giorno dell'ordine"
      tabella: shopify_orders
      espressione: "COALESCE(SUM(CASE WHEN shopify_orders.financial_status IN ('refunded', 'partially_refunded') THEN 1 ELSE 0 END), 0)"
      tempo: shopify_orders.created_at
      dipende_da:
        - shopify_orders.created_at
        - shopify_orders.shipping_country_code
        - shopify_market_regions.market_id
        - shopify_orders.financial_status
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
    tasso_di_reso:
      tipo: rapporto
      descrizione: "Tasso di reso, cioè gli ordini con rimborso divisi per gli ordini dello stesso periodo"
      numeratore: ordini_con_rimborso
      denominatore: numero_ordini
    rimborso_medio:
      tipo: rapporto
      descrizione: Importo rimborsato diviso per il numero di rimborsi
      numeratore: importo_rimborsato
      denominatore: numero_rimborsi
  parametri_richiesti:
    - {nome: periodo}
  viste_testo:
    - misura: numero_rimborsi
      livelli: {tempo: mese, luogo: mercato}
      periodo: {dal: 2025-10, al: 2026-09}
      compilata_il: 2026-10-31
      query: numero_rimborsi_per_mese_e_mercato.sql
    - misura: importo_rimborsato
      livelli: {tempo: mese, luogo: mercato}
      periodo: {dal: 2025-10, al: 2026-09}
      compilata_il: 2026-10-31
      query: importo_rimborsato_per_mese_e_mercato.sql
    - misura: ordini_con_rimborso
      livelli: {tempo: mese, luogo: mercato}
      periodo: {dal: 2025-10, al: 2026-09}
      compilata_il: 2026-10-31
      query: ordini_con_rimborso_per_mese_e_mercato.sql
    - misura: numero_ordini
      livelli: {tempo: mese, luogo: mercato}
      periodo: {dal: 2025-10, al: 2026-09}
      compilata_il: 2026-10-31
      query: numero_ordini_per_mese_e_mercato.sql
  non_usare_quando:
    - regole e costi del reso
    - tempi del rimborso
    - cause note di un aumento dei resi
  usare_quando:
    - resi per motivo
    - resi per prodotto o per taglia
    - merce rientrata in magazzino
    - elenchi di rimborsi
  query_verificate:
    - numero_rimborsi_per_mese_e_mercato.sql
    - importo_rimborsato_per_mese_e_mercato.sql
    - ordini_con_rimborso_per_mese_e_mercato.sql
    - numero_ordini_per_mese_e_mercato.sql
---

# Resi e rimborsi

Rimborsi e tasso di reso, per mercato. Le regole sono in [[politica-di-reso]], le definizioni in [[glossario-kpi]].

## Che cosa riporta la pagina

Le tabelle in fondo alla pagina riportano due cose diverse. Il numero dei rimborsi e l'importo rimborsato sono attribuiti al mese in cui il rimborso è stato emesso. Gli ordini con rimborso sono invece attribuiti al mese dell'ordine: divisi per il numero di ordini dello stesso mese danno il tasso di reso. Per un prodotto, una taglia o un motivo di reso occorre interrogare i dati.

## Andamento e interpretazione

Il mercato DACH ha il tasso di reso più alto; Iberia e Italia hanno i più bassi. I pantaloni sono la categoria più resa, gli accessori la meno resa. Circa metà dei resi ha per motivo la taglia, troppo piccola o troppo grande.

Da settembre 2026 il tasso di reso del mercato DACH è salito in modo evidente: dal 1° settembre il reso è gratuito anche in quel mercato, come riportato in [[verbale-riunione-2026-10-14]].

Dei Jeans Darsena ordinati a settembre 2026 più della metà è stata resa: un lotto aveva la cerniera difettosa. Il difetto riguarda quel solo prodotto.

## Avvertenze

Il tasso di reso degli ultimi mesi è provvisorio: cresce finché arrivano i resi degli ordini di quei mesi. Tra i rimborsi sono compresi quelli per i pacchi smarriti dal corriere.

## Dati di sintesi

Valori calcolati sui dati registrati entro il 2026-10-31.

### Numero di rimborsi per mese del rimborso e mercato

<!-- vista: numero_rimborsi -->
| Mese | Italia | DACH | Francia e Benelux | Iberia | Nord Europa |
|---|---:|---:|---:|---:|---:|
| 2025-10 | 159 | 81 | 48 | 30 | 31 |
| 2025-11 | 166 | 89 | 46 | 33 | 33 |
| 2025-12 | 259 | 119 | 87 | 36 | 66 |
| 2026-01 | 186 | 99 | 70 | 28 | 36 |
| 2026-02 | 153 | 96 | 53 | 28 | 36 |
| 2026-03 | 142 | 90 | 39 | 26 | 23 |
| 2026-04 | 134 | 89 | 47 | 30 | 39 |
| 2026-05 | 132 | 96 | 50 | 21 | 53 |
| 2026-06 | 166 | 79 | 59 | 27 | 39 |
| 2026-07 | 166 | 106 | 62 | 25 | 27 |
| 2026-08 | 152 | 90 | 49 | 48 | 42 |
| 2026-09 | 156 | 84 | 49 | 35 | 30 |

### Importo rimborsato per mese del rimborso e mercato (euro)

<!-- vista: importo_rimborsato -->
| Mese | Italia | DACH | Francia e Benelux | Iberia | Nord Europa |
|---|---:|---:|---:|---:|---:|
| 2025-10 | 14.968,38 | 7.446,15 | 4.185,35 | 2.440,75 | 2.786,17 |
| 2025-11 | 18.667,85 | 9.517,01 | 3.862,01 | 3.939,80 | 4.576,32 |
| 2025-12 | 24.907,71 | 11.635,47 | 7.576,61 | 3.181,61 | 5.799,03 |
| 2026-01 | 20.258,47 | 10.468,81 | 7.145,44 | 2.152,18 | 4.496,56 |
| 2026-02 | 14.172,41 | 9.178,32 | 4.788,08 | 2.396,38 | 2.840,43 |
| 2026-03 | 12.875,79 | 8.323,67 | 3.857,37 | 2.789,62 | 1.724,51 |
| 2026-04 | 12.837,49 | 8.357,91 | 4.440,90 | 2.463,17 | 2.701,52 |
| 2026-05 | 10.159,34 | 7.179,37 | 3.487,95 | 1.121,95 | 3.987,59 |
| 2026-06 | 12.570,24 | 6.311,12 | 4.141,59 | 1.962,23 | 2.482,39 |
| 2026-07 | 11.878,35 | 7.311,52 | 4.364,54 | 1.527,30 | 1.747,35 |
| 2026-08 | 11.423,55 | 6.335,60 | 3.068,98 | 3.043,93 | 2.124,67 |
| 2026-09 | 13.241,17 | 7.268,60 | 3.872,96 | 2.572,48 | 2.386,98 |

### Ordini con rimborso per mese dell'ordine e mercato

<!-- vista: ordini_con_rimborso -->
| Mese | Italia | DACH | Francia e Benelux | Iberia | Nord Europa |
|---|---:|---:|---:|---:|---:|
| 2025-10 | 176 | 89 | 53 | 33 | 37 |
| 2025-11 | 234 | 98 | 78 | 36 | 58 |
| 2025-12 | 205 | 115 | 63 | 30 | 42 |
| 2026-01 | 181 | 111 | 74 | 32 | 38 |
| 2026-02 | 125 | 64 | 31 | 16 | 22 |
| 2026-03 | 141 | 103 | 47 | 36 | 33 |
| 2026-04 | 128 | 97 | 54 | 19 | 48 |
| 2026-05 | 150 | 88 | 53 | 31 | 46 |
| 2026-06 | 150 | 83 | 59 | 22 | 29 |
| 2026-07 | 189 | 105 | 55 | 47 | 39 |
| 2026-08 | 125 | 60 | 45 | 32 | 30 |
| 2026-09 | 176 | 155 | 52 | 36 | 39 |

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

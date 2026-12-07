---
titolo: Clienti e riacquisti
tipo: pagina_con_dati
compilata_il: 2026-10-31
fonti: [shopify-clienti.csv]
contratto:
  versione: 2
  tabelle:
    shopify_customers:
      tempo: shopify_customers.created_at
      inserimento: shopify_customers.registrato_il
    shopify_orders:
      tempo: shopify_orders.created_at
      inserimento: shopify_orders.registrato_il
      modifica: shopify_orders.aggiornato_il
  registro_modifiche: registro_modifiche
  grana: {tempo: giorno, luogo: paese, prodotto: tutti_i_prodotti}
  copertura: {dal: 2024-01-01, aggiornamento: giornaliero}
  consolidamento_giorni: 90
  misure:
    nuovi_clienti:
      tipo: flusso
      descrizione: "Clienti creati nel periodo, cioè al primo ordine, per paese del cliente"
      tabella: shopify_customers
      espressione: COUNT(*)
      tempo: shopify_customers.created_at
      dipende_da:
        - shopify_customers.created_at
        - shopify_customers.country_code
        - shopify_market_regions.market_id
    ordini_di_riacquisto:
      tipo: flusso
      descrizione: "Ordini non annullati di clienti che avevano già fatto almeno un ordine, anche se poi annullato"
      tabella: shopify_orders
      espressione: "COALESCE(SUM(CASE WHEN shopify_orders.cancelled_at IS NULL AND shopify_orders.customer_order_index > 1 THEN 1 ELSE 0 END), 0)"
      tempo: shopify_orders.created_at
      dipende_da:
        - shopify_orders.created_at
        - shopify_orders.shipping_country_code
        - shopify_market_regions.market_id
        - shopify_orders.cancelled_at
        - shopify_orders.customer_order_index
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
    quota_riacquisto:
      tipo: rapporto
      descrizione: Ordini di riacquisto divisi per il numero di ordini
      numeratore: ordini_di_riacquisto
      denominatore: numero_ordini
  parametri_richiesti:
    - {nome: periodo, predefinito: ultimo_mese_chiuso}
  viste_testo:
    - misura: nuovi_clienti
      livelli: {tempo: mese, luogo: mercato}
      periodo: {dal: 2025-10, al: 2026-09}
      compilata_il: 2026-10-31
      query: nuovi_clienti_per_mese_e_mercato.sql
    - misura: ordini_di_riacquisto
      livelli: {tempo: mese, luogo: mercato}
      periodo: {dal: 2025-10, al: 2026-09}
      compilata_il: 2026-10-31
      query: ordini_di_riacquisto_per_mese_e_mercato.sql
    - misura: numero_ordini
      livelli: {tempo: mese, luogo: mercato}
      periodo: {dal: 2025-10, al: 2026-09}
      compilata_il: 2026-10-31
      query: numero_ordini_per_mese_e_mercato.sql
  non_usare_quando:
    - regole sulla privacy
    - iscrizione alla newsletter
    - definizione di cliente nuovo
  usare_quando:
    - clienti iscritti alla newsletter
    - clienti con più ordini
    - elenchi di clienti
  query_verificate:
    - nuovi_clienti_per_mese_e_mercato.sql
    - ordini_di_riacquisto_per_mese_e_mercato.sql
    - numero_ordini_per_mese_e_mercato.sql
---

# Clienti e riacquisti

Nuovi clienti e ordini di chi ha già acquistato, per mercato. Le definizioni sono in [[glossario-kpi]], le regole sui dati personali in [[privacy-e-dati-dei-clienti]].

## Che cosa riporta la pagina

Le tabelle in fondo alla pagina riportano, per ciascun mese e per ciascun mercato, i nuovi clienti, gli ordini di riacquisto e il numero di ordini, da cui si ricava la quota di riacquisto. Un cliente è attribuito al mercato del paese del suo indirizzo. Per un singolo paese o per un periodo diverso occorre interrogare i dati.

## Andamento e interpretazione

Circa un ordine su tre viene da un cliente che aveva già acquistato; la quota è simile in tutti i mercati. È cresciuta nel tempo: nel 2024 era intorno a un ordine su sette.

I nuovi clienti seguono l'andamento degli ordini: sono di più nei mesi delle promozioni, novembre e luglio, e di meno a febbraio e ad agosto.

## Avvertenze

Un cliente viene creato con il suo primo ordine, anche se poi l'ordine viene annullato. Per questo è un ordine di riacquisto anche quello di un cliente il cui primo ordine era stato annullato.

## Dati di sintesi

Valori calcolati sui dati registrati entro il 2026-10-31.

### Nuovi clienti per mese e mercato

<!-- vista: nuovi_clienti -->
| Mese | Italia | DACH | Francia e Benelux | Iberia | Nord Europa |
|---|---:|---:|---:|---:|---:|
| 2025-10 | 633 | 266 | 229 | 144 | 133 |
| 2025-11 | 899 | 351 | 286 | 177 | 190 |
| 2025-12 | 827 | 341 | 251 | 165 | 184 |
| 2026-01 | 718 | 324 | 267 | 159 | 141 |
| 2026-02 | 479 | 198 | 146 | 87 | 101 |
| 2026-03 | 617 | 287 | 195 | 120 | 105 |
| 2026-04 | 647 | 275 | 207 | 145 | 151 |
| 2026-05 | 687 | 310 | 230 | 149 | 134 |
| 2026-06 | 710 | 299 | 223 | 154 | 127 |
| 2026-07 | 844 | 336 | 283 | 178 | 163 |
| 2026-08 | 572 | 233 | 205 | 133 | 115 |
| 2026-09 | 693 | 277 | 241 | 146 | 112 |

### Ordini di riacquisto per mese e mercato

<!-- vista: ordini_di_riacquisto -->
| Mese | Italia | DACH | Francia e Benelux | Iberia | Nord Europa |
|---|---:|---:|---:|---:|---:|
| 2025-10 | 288 | 115 | 74 | 67 | 48 |
| 2025-11 | 413 | 159 | 136 | 78 | 80 |
| 2025-12 | 360 | 136 | 120 | 88 | 77 |
| 2026-01 | 312 | 134 | 112 | 72 | 70 |
| 2026-02 | 270 | 96 | 68 | 55 | 48 |
| 2026-03 | 284 | 146 | 100 | 67 | 59 |
| 2026-04 | 297 | 134 | 84 | 55 | 60 |
| 2026-05 | 340 | 138 | 124 | 77 | 73 |
| 2026-06 | 326 | 124 | 113 | 60 | 63 |
| 2026-07 | 418 | 167 | 134 | 79 | 72 |
| 2026-08 | 259 | 113 | 86 | 63 | 62 |
| 2026-09 | 332 | 150 | 102 | 61 | 77 |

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

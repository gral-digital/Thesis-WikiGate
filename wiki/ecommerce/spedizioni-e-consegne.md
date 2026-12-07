---
titolo: Spedizioni e consegne
tipo: pagina_con_dati
compilata_il: 2026-10-31
fonti: [shopify-spedizioni.csv, contratti-corrieri.pdf]
contratto:
  versione: 2
  tabelle:
    shopify_fulfillments:
      tempo: shopify_fulfillments.created_at
      inserimento: shopify_fulfillments.registrato_il
      modifica: shopify_fulfillments.aggiornato_il
    shopify_orders:
      tempo: shopify_orders.created_at
      inserimento: shopify_orders.registrato_il
      modifica: shopify_orders.aggiornato_il
  registro_modifiche: registro_modifiche
  grana: {tempo: giorno, luogo: paese, prodotto: tutti_i_prodotti}
  copertura: {dal: 2024-01-01, aggiornamento: giornaliero}
  consolidamento_giorni: 60
  misure:
    spedizioni:
      tipo: flusso
      descrizione: "Spedizioni partite dal magazzino, per giorno di partenza e paese di destinazione"
      tabella: shopify_fulfillments
      espressione: COUNT(*)
      tempo: shopify_fulfillments.created_at
      dipende_da:
        - shopify_fulfillments.created_at
        - shopify_fulfillments.order_id
        - shopify_orders.shipping_country_code
        - shopify_market_regions.market_id
    consegne_effettuate:
      tipo: flusso
      descrizione: Spedizioni partite nel periodo che risultano consegnate
      tabella: shopify_fulfillments
      espressione: COUNT(shopify_fulfillments.delivered_at)
      tempo: shopify_fulfillments.created_at
      dipende_da:
        - shopify_fulfillments.created_at
        - shopify_fulfillments.order_id
        - shopify_orders.shipping_country_code
        - shopify_market_regions.market_id
        - shopify_fulfillments.delivered_at
    consegne_in_ritardo:
      tipo: flusso
      descrizione: Spedizioni partite nel periodo e consegnate dopo la data stimata
      tabella: shopify_fulfillments
      espressione: "COALESCE(SUM(CASE WHEN shopify_fulfillments.delivered_at > shopify_fulfillments.estimated_delivery_at THEN 1 ELSE 0 END), 0)"
      tempo: shopify_fulfillments.created_at
      dipende_da:
        - shopify_fulfillments.created_at
        - shopify_fulfillments.order_id
        - shopify_orders.shipping_country_code
        - shopify_market_regions.market_id
        - shopify_fulfillments.delivered_at
        - shopify_fulfillments.estimated_delivery_at
    giorni_di_consegna:
      tipo: flusso
      descrizione: "Giorni tra partenza e consegna, sommati sulle spedizioni consegnate; serve al tempo medio"
      tabella: shopify_fulfillments
      espressione: "COALESCE(SUM(CAST(julianday(shopify_fulfillments.delivered_at) - julianday(shopify_fulfillments.created_at) AS INTEGER)), 0)"
      tempo: shopify_fulfillments.created_at
      dipende_da:
        - shopify_fulfillments.created_at
        - shopify_fulfillments.order_id
        - shopify_orders.shipping_country_code
        - shopify_market_regions.market_id
        - shopify_fulfillments.delivered_at
    tasso_di_ritardo:
      tipo: rapporto
      descrizione: Consegne in ritardo divise per le consegne effettuate
      numeratore: consegne_in_ritardo
      denominatore: consegne_effettuate
    tempo_medio_di_consegna:
      tipo: rapporto
      descrizione: Giorni di consegna divisi per le consegne effettuate
      numeratore: giorni_di_consegna
      denominatore: consegne_effettuate
  parametri_richiesti:
    - {nome: periodo}
  viste_testo:
    - misura: spedizioni
      livelli: {tempo: mese, luogo: mercato}
      periodo: {dal: 2025-10, al: 2026-09}
      compilata_il: 2026-10-31
      query: spedizioni_per_mese_e_mercato.sql
    - misura: consegne_effettuate
      livelli: {tempo: mese, luogo: mercato}
      periodo: {dal: 2025-10, al: 2026-09}
      compilata_il: 2026-10-31
      query: consegne_effettuate_per_mese_e_mercato.sql
    - misura: consegne_in_ritardo
      livelli: {tempo: mese, luogo: mercato}
      periodo: {dal: 2025-10, al: 2026-09}
      compilata_il: 2026-10-31
      query: consegne_in_ritardo_per_mese_e_mercato.sql
    - misura: giorni_di_consegna
      livelli: {tempo: mese, luogo: mercato}
      periodo: {dal: 2025-10, al: 2026-09}
      compilata_il: 2026-10-31
      query: giorni_di_consegna_per_mese_e_mercato.sql
  non_usare_quando:
    - tempi di consegna previsti
    - corrieri usati in un mercato
    - cause note di un aumento dei ritardi
  usare_quando:
    - consegne per corriere
    - spedizioni con molti giorni di ritardo
    - elenchi di spedizioni
  query_verificate:
    - spedizioni_per_mese_e_mercato.sql
    - consegne_effettuate_per_mese_e_mercato.sql
    - consegne_in_ritardo_per_mese_e_mercato.sql
    - giorni_di_consegna_per_mese_e_mercato.sql
---

# Spedizioni e consegne

Spedizioni, consegne e ritardi, per mercato di destinazione. I corrieri e i tempi previsti sono in [[spedizioni-e-corrieri]].

## Che cosa riporta la pagina

Le tabelle in fondo alla pagina riportano, per ciascun mese di partenza e per ciascun mercato, le spedizioni, le consegne effettuate, le consegne in ritardo e i giorni complessivi di consegna. Se ne ricavano il tasso di ritardo e il tempo medio di consegna. Per un corriere, per un paese o per un periodo diverso occorre interrogare i dati.

## Andamento e interpretazione

L'Italia ha il tempo medio di consegna più breve e il tasso di ritardo più basso; il Nord Europa ha i tempi più lunghi. A dicembre i ritardi aumentano per il picco dei volumi.

A giugno 2026 il tasso di ritardo del mercato DACH è salito in modo evidente: dall'8 al 19 giugno uno sciopero ha fermato il centro di smistamento di AlpenLogistik a Monaco. Sono arrivate in ritardo soprattutto le spedizioni affidate ad AlpenLogistik in quei giorni e in quelli appena precedenti.

## Avvertenze

Le spedizioni sono attribuite al mese di partenza. Le spedizioni degli ultimi giorni del mese vengono consegnate nei giorni successivi, e una piccola parte delle conferme di consegna viene registrata con un ritardo che arriva a tre settimane: consegne e ritardi dell'ultimo mese possono quindi crescere dopo la compilazione della pagina.

## Dati di sintesi

Valori calcolati sui dati registrati entro il 2026-10-31.

### Spedizioni per mese di partenza e mercato

<!-- vista: spedizioni -->
| Mese | Italia | DACH | Francia e Benelux | Iberia | Nord Europa |
|---|---:|---:|---:|---:|---:|
| 2025-10 | 887 | 371 | 292 | 205 | 178 |
| 2025-11 | 1117 | 446 | 368 | 224 | 231 |
| 2025-12 | 1364 | 541 | 418 | 278 | 289 |
| 2026-01 | 1025 | 453 | 378 | 228 | 208 |
| 2026-02 | 748 | 301 | 213 | 141 | 155 |
| 2026-03 | 879 | 418 | 286 | 188 | 158 |
| 2026-04 | 942 | 399 | 284 | 194 | 211 |
| 2026-05 | 950 | 412 | 337 | 206 | 199 |
| 2026-06 | 1073 | 444 | 344 | 225 | 195 |
| 2026-07 | 1252 | 500 | 416 | 253 | 229 |
| 2026-08 | 825 | 353 | 284 | 193 | 181 |
| 2026-09 | 1002 | 422 | 334 | 205 | 178 |

### Consegne effettuate per mese di partenza e mercato

<!-- vista: consegne_effettuate -->
| Mese | Italia | DACH | Francia e Benelux | Iberia | Nord Europa |
|---|---:|---:|---:|---:|---:|
| 2025-10 | 886 | 370 | 291 | 204 | 177 |
| 2025-11 | 1109 | 443 | 368 | 224 | 230 |
| 2025-12 | 1355 | 539 | 416 | 277 | 289 |
| 2026-01 | 1021 | 453 | 378 | 228 | 208 |
| 2026-02 | 746 | 301 | 212 | 141 | 154 |
| 2026-03 | 877 | 416 | 285 | 186 | 157 |
| 2026-04 | 942 | 399 | 284 | 194 | 210 |
| 2026-05 | 946 | 410 | 337 | 205 | 199 |
| 2026-06 | 1067 | 443 | 342 | 224 | 195 |
| 2026-07 | 1246 | 498 | 416 | 252 | 228 |
| 2026-08 | 818 | 352 | 282 | 193 | 181 |
| 2026-09 | 998 | 420 | 334 | 204 | 177 |

### Consegne in ritardo per mese di partenza e mercato

<!-- vista: consegne_in_ritardo -->
| Mese | Italia | DACH | Francia e Benelux | Iberia | Nord Europa |
|---|---:|---:|---:|---:|---:|
| 2025-10 | 39 | 17 | 34 | 15 | 17 |
| 2025-11 | 72 | 36 | 48 | 24 | 22 |
| 2025-12 | 122 | 58 | 71 | 40 | 46 |
| 2026-01 | 65 | 28 | 26 | 15 | 25 |
| 2026-02 | 49 | 25 | 20 | 17 | 11 |
| 2026-03 | 52 | 34 | 30 | 12 | 17 |
| 2026-04 | 54 | 32 | 35 | 23 | 23 |
| 2026-05 | 56 | 41 | 36 | 18 | 22 |
| 2026-06 | 62 | 83 | 31 | 22 | 24 |
| 2026-07 | 85 | 45 | 45 | 17 | 24 |
| 2026-08 | 55 | 27 | 24 | 19 | 20 |
| 2026-09 | 63 | 25 | 37 | 17 | 12 |

### Giorni complessivi di consegna per mese di partenza e mercato

<!-- vista: giorni_di_consegna -->
| Mese | Italia | DACH | Francia e Benelux | Iberia | Nord Europa |
|---|---:|---:|---:|---:|---:|
| 2025-10 | 1739 | 1465 | 1209 | 1027 | 1118 |
| 2025-11 | 2218 | 1770 | 1518 | 1120 | 1435 |
| 2025-12 | 2686 | 2157 | 1805 | 1443 | 1897 |
| 2026-01 | 2040 | 1795 | 1499 | 1131 | 1312 |
| 2026-02 | 1467 | 1221 | 859 | 727 | 951 |
| 2026-03 | 1640 | 1690 | 1152 | 932 | 1018 |
| 2026-04 | 1786 | 1619 | 1195 | 994 | 1304 |
| 2026-05 | 1858 | 1658 | 1367 | 1054 | 1271 |
| 2026-06 | 2016 | 1925 | 1358 | 1113 | 1266 |
| 2026-07 | 2492 | 2046 | 1704 | 1246 | 1415 |
| 2026-08 | 1606 | 1398 | 1111 | 964 | 1139 |
| 2026-09 | 1938 | 1666 | 1401 | 1034 | 1103 |

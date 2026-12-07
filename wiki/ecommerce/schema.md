---
titolo: Schema della wiki
tipo: schema
gerarchie:
  tempo: [giorno, mese, trimestre, anno]
  luogo: [paese, mercato, tutti_i_mercati]
  prodotto: [variante, prodotto, categoria, tutti_i_prodotti]
livelli:
  paese: shopify_market_regions.country_name
  mercato: shopify_markets.name
  variante: shopify_variants.sku
  prodotto: shopify_products.title
  categoria: shopify_products.product_type
relazioni:
  - {da: shopify_market_regions.market_id, a: shopify_markets.id}
  - {da: shopify_orders.shipping_country_code, a: shopify_market_regions.country_code}
  - {da: shopify_orders.customer_id, a: shopify_customers.id}
  - {da: shopify_orders.discount_code, a: shopify_discount_codes.code}
  - {da: shopify_customers.country_code, a: shopify_market_regions.country_code}
  - {da: shopify_order_lines.order_id, a: shopify_orders.id}
  - {da: shopify_order_lines.product_id, a: shopify_products.id}
  - {da: shopify_order_lines.variant_id, a: shopify_variants.id}
  - {da: shopify_variants.product_id, a: shopify_products.id}
  - {da: shopify_fulfillments.order_id, a: shopify_orders.id}
  - {da: shopify_refunds.order_id, a: shopify_orders.id}
  - {da: shopify_refund_lines.refund_id, a: shopify_refunds.id}
  - {da: shopify_refund_lines.order_line_id, a: shopify_order_lines.id}
  - {da: wms_ordini_fornitore.fornitore_id, a: wms_fornitori.id}
  - {da: wms_ordini_fornitore.sku, a: shopify_variants.sku}
  - {da: wms_giacenze.sku, a: shopify_variants.sku}
registro_caricamenti: {tabella: caricamenti, identificativo: id, data: eseguito_il}
---

# Schema della wiki

Questo file stabilisce le convenzioni che l'agente segue quando mantiene la wiki e quando risponde alle domande. Le fonti grezze stanno nella cartella `fonti/` e non vengono mai modificate.

## Tipi di pagina

- `pagina_testuale`: regole, procedure e definizioni.
- `pagina_con_dati`: argomenti che hanno una controparte nel database. Il frontmatter contiene il contratto di discesa; la sezione «Dati di sintesi» contiene le viste del testo.

## Il database

Il database dei report è caricato ogni notte da due fonti. Le tabelle `shopify_*` riportano gli oggetti di Shopify con i nomi dei campi originali: mercati e paesi, prodotti e varianti, clienti, ordini e righe d'ordine, spedizioni, rimborsi, codici sconto. Le tabelle `wms_*` vengono dal gestionale di magazzino: fornitori, ordini ai fornitori e giacenze di fine mese. Le date sono riportate senza l'ora, nel fuso del negozio. A ogni riga il caricamento aggiunge `registrato_il`, la data in cui la riga è entrata nel database, e `aggiornato_il`; le modifiche successive sono annotate in `registro_modifiche`.

## Regole per le pagine con dati

1. I valori numerici compaiono soltanto nelle tabelle della sezione «Dati di sintesi». Le tabelle sono prodotte eseguendo le query verificate della cartella `query/` e non vanno mai scritte o corrette a mano.
2. La prosa interpreta i valori e ne spiega le cause, senza riportare numeri che non siano nelle tabelle.
3. Ogni vista del testo dichiara misura, livelli, periodo e data di compilazione.
4. Un rapporto non si memorizza: si dichiarano numeratore e denominatore e lo si ricava dai componenti.

## Gerarchie, livelli e relazioni

Le gerarchie dei livelli, la colonna che identifica i membri di ciascun livello e le relazioni tra le tabelle sono dichiarate nel frontmatter di questo file e valgono per tutti i contratti. Il tempo si articola in giorno, mese, trimestre e anno; il luogo in paese e mercato; il prodotto in variante, prodotto e categoria.

Il luogo di un ordine è il paese a cui viene spedito. Ogni paese appartiene a un solo mercato, ogni variante a un solo prodotto e ogni prodotto a una sola categoria: il valore di un livello è la somma dei valori dei suoi membri. Giacenze e ordini ai fornitori non hanno un mercato: le loro tabelle riportano un solo valore per mese.

## Come rispondere alle domande

Per le domande che riguardano una pagina con dati si segue la skill `discesa-nei-dati`.

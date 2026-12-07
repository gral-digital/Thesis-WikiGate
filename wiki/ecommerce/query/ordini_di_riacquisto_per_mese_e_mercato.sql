-- Ordini non annullati di clienti che avevano gia' fatto almeno un ordine, anche se poi annullato
SELECT strftime('%Y-%m', o.created_at) AS mese, m.name AS mercato, COUNT(*) AS ordini_di_riacquisto
FROM shopify_orders o
JOIN shopify_market_regions r ON r.country_code = o.shipping_country_code
JOIN shopify_markets m ON m.id = r.market_id
WHERE o.created_at BETWEEN :dal AND :al AND o.cancelled_at IS NULL AND o.customer_order_index > 1
GROUP BY mese, mercato

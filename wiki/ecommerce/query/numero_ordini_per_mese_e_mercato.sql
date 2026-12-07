-- Ordini non annullati per mese dell'ordine e mercato di spedizione
SELECT strftime('%Y-%m', o.created_at) AS mese, m.name AS mercato, COUNT(*) AS numero_ordini
FROM shopify_orders o
JOIN shopify_market_regions r ON r.country_code = o.shipping_country_code
JOIN shopify_markets m ON m.id = r.market_id
WHERE o.created_at BETWEEN :dal AND :al AND o.cancelled_at IS NULL
GROUP BY mese, mercato

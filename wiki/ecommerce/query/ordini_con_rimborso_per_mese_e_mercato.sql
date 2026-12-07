-- Ordini del mese per i quali e' stato emesso un rimborso
SELECT strftime('%Y-%m', o.created_at) AS mese, m.name AS mercato, COUNT(*) AS ordini_con_rimborso
FROM shopify_orders o
JOIN shopify_market_regions r ON r.country_code = o.shipping_country_code
JOIN shopify_markets m ON m.id = r.market_id
WHERE o.created_at BETWEEN :dal AND :al AND o.financial_status IN ('refunded', 'partially_refunded')
GROUP BY mese, mercato

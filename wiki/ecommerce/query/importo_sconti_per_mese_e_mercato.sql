-- Sconti applicati agli ordini non annullati
SELECT strftime('%Y-%m', o.created_at) AS mese, m.name AS mercato, ROUND(SUM(o.total_discounts), 2) AS importo_sconti
FROM shopify_orders o
JOIN shopify_market_regions r ON r.country_code = o.shipping_country_code
JOIN shopify_markets m ON m.id = r.market_id
WHERE o.created_at BETWEEN :dal AND :al AND o.cancelled_at IS NULL
GROUP BY mese, mercato

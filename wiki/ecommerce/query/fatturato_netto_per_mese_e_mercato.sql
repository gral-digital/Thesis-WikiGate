-- Fatturato al netto dei rimborsi, per mese dell'ordine
SELECT strftime('%Y-%m', o.created_at) AS mese, m.name AS mercato, ROUND(SUM(o.current_subtotal_price), 2) AS fatturato_netto
FROM shopify_orders o
JOIN shopify_market_regions r ON r.country_code = o.shipping_country_code
JOIN shopify_markets m ON m.id = r.market_id
WHERE o.created_at BETWEEN :dal AND :al
GROUP BY mese, mercato

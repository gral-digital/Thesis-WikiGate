-- Importo rimborsato per mese del rimborso
SELECT strftime('%Y-%m', rf.created_at) AS mese, m.name AS mercato, ROUND(SUM(rf.amount), 2) AS importo_rimborsato
FROM shopify_refunds rf
JOIN shopify_orders o ON o.id = rf.order_id
JOIN shopify_market_regions r ON r.country_code = o.shipping_country_code
JOIN shopify_markets m ON m.id = r.market_id
WHERE rf.created_at BETWEEN :dal AND :al
GROUP BY mese, mercato

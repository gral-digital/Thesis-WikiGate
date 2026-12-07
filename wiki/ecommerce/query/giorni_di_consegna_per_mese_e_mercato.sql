-- Giorni complessivi tra partenza e consegna delle spedizioni consegnate
SELECT strftime('%Y-%m', f.created_at) AS mese, m.name AS mercato, CAST(TOTAL(julianday(f.delivered_at) - julianday(f.created_at)) AS INTEGER) AS giorni_di_consegna
FROM shopify_fulfillments f
JOIN shopify_orders o ON o.id = f.order_id
JOIN shopify_market_regions r ON r.country_code = o.shipping_country_code
JOIN shopify_markets m ON m.id = r.market_id
WHERE f.created_at BETWEEN :dal AND :al
GROUP BY mese, mercato

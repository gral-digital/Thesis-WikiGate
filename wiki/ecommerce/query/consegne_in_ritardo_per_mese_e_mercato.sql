-- Spedizioni del mese consegnate dopo la data stimata
SELECT strftime('%Y-%m', f.created_at) AS mese, m.name AS mercato, COUNT(*) AS consegne_in_ritardo
FROM shopify_fulfillments f
JOIN shopify_orders o ON o.id = f.order_id
JOIN shopify_market_regions r ON r.country_code = o.shipping_country_code
JOIN shopify_markets m ON m.id = r.market_id
WHERE f.created_at BETWEEN :dal AND :al AND f.delivered_at > f.estimated_delivery_at
GROUP BY mese, mercato

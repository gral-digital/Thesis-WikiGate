-- Prezzo dei prodotti al netto degli sconti, negli ordini non annullati
SELECT strftime('%Y-%m', o.created_at) AS mese, m.name AS mercato, ROUND(SUM(l.price * l.quantity - l.total_discount), 2) AS fatturato
FROM shopify_order_lines l
JOIN shopify_orders o ON o.id = l.order_id
JOIN shopify_market_regions r ON r.country_code = o.shipping_country_code
JOIN shopify_markets m ON m.id = r.market_id
WHERE o.created_at BETWEEN :dal AND :al AND o.cancelled_at IS NULL
GROUP BY mese, mercato

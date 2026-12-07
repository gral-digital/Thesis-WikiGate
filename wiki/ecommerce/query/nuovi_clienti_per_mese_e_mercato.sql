-- Clienti per mese di creazione e mercato del paese
SELECT strftime('%Y-%m', c.created_at) AS mese, m.name AS mercato, COUNT(*) AS nuovi_clienti
FROM shopify_customers c
JOIN shopify_market_regions r ON r.country_code = c.country_code
JOIN shopify_markets m ON m.id = r.market_id
WHERE c.created_at BETWEEN :dal AND :al
GROUP BY mese, mercato

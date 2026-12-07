-- Fatturato (somma degli importi degli ordini consegnati) per mese e area
SELECT strftime('%Y-%m', ordini.data_consegna) AS mese, aree.nome AS area,
       ROUND(SUM(ordini.importo), 2) AS fatturato
FROM ordini
JOIN punti_vendita ON punti_vendita.id = ordini.punto_vendita_id
JOIN aree ON aree.id = punti_vendita.area_id
WHERE ordini.data_consegna BETWEEN :dal AND :al
GROUP BY mese, area

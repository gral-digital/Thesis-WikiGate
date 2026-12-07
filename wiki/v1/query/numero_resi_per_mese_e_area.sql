-- Numero di resi per mese (data del reso) e area del punto vendita
SELECT strftime('%Y-%m', resi.data_reso) AS mese, aree.nome AS area, COUNT(*) AS numero_resi
FROM resi
JOIN ordini ON ordini.id = resi.ordine_id
JOIN punti_vendita ON punti_vendita.id = ordini.punto_vendita_id
JOIN aree ON aree.id = punti_vendita.area_id
WHERE resi.data_reso BETWEEN :dal AND :al
GROUP BY mese, area

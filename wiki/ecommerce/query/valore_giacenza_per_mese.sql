-- Valore al costo dei pezzi disponibili alla rilevazione di fine mese
SELECT strftime('%Y-%m', data_rilevazione) AS mese, 'Totale' AS luogo, ROUND(SUM(valore), 2) AS valore_giacenza
FROM wms_giacenze
WHERE data_rilevazione BETWEEN :dal AND :al
GROUP BY mese

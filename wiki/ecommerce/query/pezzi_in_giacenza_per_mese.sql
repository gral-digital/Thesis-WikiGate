-- Pezzi disponibili alla rilevazione di fine mese
SELECT strftime('%Y-%m', data_rilevazione) AS mese, 'Totale' AS luogo, SUM(quantita) AS pezzi_in_giacenza
FROM wms_giacenze
WHERE data_rilevazione BETWEEN :dal AND :al
GROUP BY mese

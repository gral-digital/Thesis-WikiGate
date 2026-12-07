-- Pezzi ordinati ai fornitori per mese dell'ordine
SELECT strftime('%Y-%m', data_ordine) AS mese, 'Totale' AS luogo, SUM(quantita) AS pezzi_ordinati
FROM wms_ordini_fornitore
WHERE data_ordine BETWEEN :dal AND :al
GROUP BY mese

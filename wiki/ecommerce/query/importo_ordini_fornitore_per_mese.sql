-- Importo degli ordini ai fornitori per mese dell'ordine
SELECT strftime('%Y-%m', data_ordine) AS mese, 'Totale' AS luogo, ROUND(SUM(importo), 2) AS importo_ordini_fornitore
FROM wms_ordini_fornitore
WHERE data_ordine BETWEEN :dal AND :al
GROUP BY mese

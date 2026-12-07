---
titolo: Scorte di magazzino
tipo: pagina_con_dati
compilata_il: 2026-10-31
fonti: [magazzino-giacenze.csv]
contratto:
  versione: 2
  tabelle:
    wms_giacenze:
      tempo: wms_giacenze.data_rilevazione
      inserimento: wms_giacenze.registrato_il
      modifica: wms_giacenze.aggiornato_il
  registro_modifiche: registro_modifiche
  grana: {tempo: mese, luogo: tutti_i_mercati, prodotto: variante}
  copertura: {dal: 2024-01-01, aggiornamento: giornaliero}
  consolidamento_giorni: 45
  misure:
    pezzi_in_giacenza:
      tipo: stock
      descrizione: Pezzi disponibili in magazzino alla rilevazione di fine mese
      tabella: wms_giacenze
      espressione: SUM(wms_giacenze.quantita)
      tempo: wms_giacenze.data_rilevazione
      dipende_da: [wms_giacenze.quantita, wms_giacenze.data_rilevazione, wms_giacenze.sku]
    valore_giacenza:
      tipo: stock
      descrizione: Valore al costo standard dei pezzi disponibili alla rilevazione di fine mese
      tabella: wms_giacenze
      espressione: "ROUND(SUM(wms_giacenze.valore), 2)"
      tempo: wms_giacenze.data_rilevazione
      dipende_da: [wms_giacenze.valore, wms_giacenze.data_rilevazione, wms_giacenze.sku]
  parametri_richiesti:
    - {nome: periodo}
  viste_testo:
    - misura: pezzi_in_giacenza
      livelli: {tempo: mese, luogo: tutti_i_mercati}
      periodo: {dal: 2025-10, al: 2026-09}
      compilata_il: 2026-10-31
      query: pezzi_in_giacenza_per_mese.sql
    - misura: valore_giacenza
      livelli: {tempo: mese, luogo: tutti_i_mercati}
      periodo: {dal: 2025-10, al: 2026-09}
      compilata_il: 2026-10-31
      query: valore_giacenza_per_mese.sql
  non_usare_quando:
    - regole di riordino
    - procedura di inventario
    - che cosa succede quando un articolo è esaurito
  usare_quando:
    - varianti esaurite
    - articoli con la giacenza più alta o più bassa
    - elenchi di giacenze
  query_verificate: [pezzi_in_giacenza_per_mese.sql, valore_giacenza_per_mese.sql]
---

# Scorte di magazzino

Giacenze del magazzino a fine mese. Le regole di riordino sono in [[politica-di-riordino]], la rilevazione in [[magazzino-e-logistica]].

## Che cosa riporta la pagina

Le tabelle in fondo alla pagina riportano, per ciascuna rilevazione di fine mese, i pezzi in giacenza e il loro valore al costo. Sono misure di stock: il valore di un mese non si somma a quello di un altro mese. Il magazzino è uno solo e le giacenze non sono divise per mercato. Per una categoria, un prodotto o una variante occorre interrogare i dati.

## Andamento e interpretazione

Nei dodici mesi riportati le scorte sono più basse a fine novembre, dopo il Black Friday, e a fine luglio, dopo i saldi estivi. Sono più alte a fine febbraio e a fine agosto: arriva la merce per la stagione successiva e gli ordini sono al minimo.

A fine mese le varianti esaurite sono poche. Un ordine che contiene un articolo esaurito parte quando la merce arriva dal fornitore.

## Avvertenze

Le giacenze possono essere corrette da rettifiche inventariali registrate fino a 35 giorni dopo la rilevazione, più frequenti dopo le conte fisiche di giugno e di dicembre: i valori dell'ultima rilevazione riportata possono quindi cambiare dopo la compilazione della pagina.

## Dati di sintesi

Valori calcolati sui dati registrati entro il 2026-10-31.

### Pezzi in giacenza a fine mese

<!-- vista: pezzi_in_giacenza -->
| Mese | Totale |
|---|---:|
| 2025-10 | 4980 |
| 2025-11 | 4480 |
| 2025-12 | 4899 |
| 2026-01 | 5697 |
| 2026-02 | 6691 |
| 2026-03 | 5836 |
| 2026-04 | 4893 |
| 2026-05 | 5102 |
| 2026-06 | 5597 |
| 2026-07 | 4736 |
| 2026-08 | 6856 |
| 2026-09 | 5653 |

### Valore delle giacenze a fine mese (euro)

<!-- vista: valore_giacenza -->
| Mese | Totale |
|---|---:|
| 2025-10 | 108.460,74 |
| 2025-11 | 100.526,79 |
| 2025-12 | 123.044,34 |
| 2026-01 | 144.182,23 |
| 2026-02 | 170.870,75 |
| 2026-03 | 151.424,59 |
| 2026-04 | 131.530,94 |
| 2026-05 | 124.931,24 |
| 2026-06 | 131.690,54 |
| 2026-07 | 109.130,26 |
| 2026-08 | 148.049,35 |
| 2026-09 | 125.187,87 |

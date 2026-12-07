---
titolo: Schema della wiki
tipo: schema
gerarchie:
  tempo: [giorno, mese, trimestre, anno]
  luogo: [punto_vendita, area, nazione]
  prodotto: [articolo, categoria, tutti]
livelli:
  punto_vendita: punti_vendita.nome
  area: aree.nome
  articolo: articoli.nome
  categoria: articoli.categoria
relazioni:
  - {da: resi.ordine_id, a: ordini.id}
  - {da: ordini.punto_vendita_id, a: punti_vendita.id}
  - {da: punti_vendita.area_id, a: aree.id}
  - {da: ordini.articolo_id, a: articoli.id}
registro_caricamenti: {tabella: caricamenti, identificativo: id, data: eseguito_il}
---

# Schema della wiki

Questo file stabilisce le convenzioni che l'agente segue quando mantiene la wiki e quando risponde alle domande. Le fonti grezze stanno nella cartella `fonti/` e non vengono mai modificate.

## Tipi di pagina

- `pagina_testuale`: concetti, procedure e definizioni.
- `pagina_con_dati`: argomenti che hanno una controparte nel database. Il frontmatter contiene il contratto di discesa; la sezione «Dati di sintesi» contiene le viste del testo.

## Regole per le pagine con dati

1. I valori numerici compaiono soltanto nelle tabelle della sezione «Dati di sintesi». Le tabelle sono prodotte eseguendo le query verificate della cartella `query/` e non vanno mai scritte o corrette a mano.
2. La prosa interpreta i valori e ne spiega le cause, senza riportare numeri che non siano nelle tabelle.
3. Ogni vista del testo dichiara misura, livelli, periodo e data di compilazione.
4. Un rapporto non si memorizza: si dichiarano numeratore e denominatore e lo si ricava dai componenti.

## Gerarchie, livelli e relazioni

Le gerarchie dei livelli, la colonna che identifica i membri di ciascun livello e le relazioni tra le tabelle sono dichiarate nel frontmatter di questo file e valgono per tutti i contratti. Il tempo si articola in giorno, mese, trimestre e anno; il luogo in punto vendita, area e nazione; il prodotto in articolo e categoria.

Ogni punto vendita appartiene a una sola area e ogni articolo a una sola categoria; tutti gli ordini hanno un punto vendita e un articolo. Le gerarchie sono quindi complete e senza sovrapposizioni: il valore di un livello è la somma dei valori dei suoi membri.

## Caricamento dei dati

Il database viene caricato una volta per notte. Ogni caricamento è annotato nella tabella indicata dal campo `registro_caricamenti`.

## Come rispondere alle domande

Per le domande che riguardano una pagina con dati si segue la skill `discesa-nei-dati`.

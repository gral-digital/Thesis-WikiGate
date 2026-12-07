# Thesis-WikiGate

**Una wiki compilata come porta d'accesso ai dati strutturati.** Codice e prove della tesi su una knowledge base
ibrida per agenti basati su modelli linguistici (LLM): una wiki scritta dal modello conserva la conoscenza
testuale e, insieme, dice all'agente quando un numero va letto dal database.

## Il problema

Un'azienda ha due archivi.

- **La wiki**: pagine che spiegano regole, procedure e andamenti, compilate e aggiornate da un LLM. Riportano
  anche numeri di sintesi, ma fermi al giorno in cui la pagina è stata compilata.
- **Il database**: i valori esatti, aggiornati ogni notte dai sistemi gestionali, ma senza spiegazioni.

Un agente che risponde alle domande deve capire, ogni volta, se il numero scritto nella pagina basta o se va
letto dal database. Se si fida sempre della pagina rischia un valore superato; se interroga sempre il database
spende più tempo e più token, e deve scrivere da solo le query su tabelle che non conosce.

## La proposta

Le pagine che riportano dati portano in cima un **contratto**: una scheda che dichiara quali tabelle descrivono
l'argomento, come si calcola ogni misura e quali valori il testo riporta già. Uno strumento, `risolvi`, legge il
contratto e decide in modo deterministico, senza affidarsi al giudizio del modello, se rispondere dal testo,
scendere nei dati o chiedere un chiarimento.

```mermaid
flowchart LR
  Q(["Domanda"]) --> P["Pagina della wiki<br/>con contratto"] --> R{{"risolvi"}}
  R -->|"testo valido"| T["Risposta dal testo"]
  R -->|"testo superato<br/>o assente"| D[("Database")]
```

La wiki resta ciò che è nel pattern originale, l'archivio della conoscenza testuale: a una domanda su una
procedura l'agente risponde leggendo una pagina, e il database non interviene. In più diventa la porta d'accesso
ai dati: è il contratto, scritto nella pagina, a dire dove sono e come si leggono.

## Il contratto

Un esempio abbreviato, dalla pagina [`wiki/ecommerce/resi-e-rimborsi.md`](wiki/ecommerce/resi-e-rimborsi.md):

```yaml
titolo: Resi e rimborsi
tipo: pagina_con_dati
compilata_il: 2026-10-31                   # i numeri del testo sono fermi a questa data
contratto:
  registro_modifiche: registro_modifiche   # dove il database annota le righe cambiate
  misure:
    numero_rimborsi:                       # come si calcola dal database
      tabella: shopify_refunds
      espressione: COUNT(*)
      tempo: shopify_refunds.created_at
  viste_testo:                             # che cosa la pagina riporta già
    - misura: numero_rimborsi
      livelli: {tempo: mese, luogo: mercato}
      periodo: {dal: 2025-10, al: 2026-09}
  parametri_richiesti:
    - {nome: periodo}                      # senza un periodo non si risponde a caso
  non_usare_quando: [regole e costi del reso, tempi del rimborso]
  usare_quando: [resi per motivo, resi per prodotto o per taglia]
```

Sotto il contratto la pagina è normale prosa, seguita dalle tabelle dei valori di sintesi. La forma del
contratto è fissata da un JSON Schema ([`schema/contratto.schema.json`](schema/contratto.schema.json)).

## Come si decide: testo o database

Il modello legge il contratto e classifica la domanda, seguendo la procedura della
[skill](skill/discesa-nei-dati/SKILL.md):

- una definizione o una procedura: risponde dalla prosa, senza toccare i dati;
- un elenco o un filtro che il contratto non dichiara: scrive lui la query;
- il valore di una misura dichiarata: chiama `risolvi`. Se manca il periodo, `risolvi` chiede un chiarimento
  o usa il periodo predefinito e lo dichiara; altrimenti fa due controlli.

```mermaid
flowchart LR
  Q(["Domanda"]) --> V["Il testo della pagina<br/>riporta il valore?"]
  V -->|"sì"| S["Modificato dopo<br/>la compilazione?"]
  S -->|"no"| T["Risposta dal testo"]
  V -->|"no"| D[("Database")]
  S -->|"sì"| D
```

Il testo riporta il valore se una sua tabella ha la stessa misura, copre il periodo chiesto e ha un livello
di dettaglio compatibile: dai rimborsi per mercato e per mese si ricava un trimestre, ma non un singolo paese.
Ogni risposta dichiara la fonte e la data a cui il valore è aggiornato: “dalla pagina, compilata il 31 ottobre”
oppure “dal database, aggiornato al 19 novembre”. Le query sulle misure dichiarate le genera lo strumento dalla
definizione nel contratto; il modello le scrive soltanto per ciò che il contratto non dichiara.

## Un esempio

“Quanti rimborsi in Italia a settembre 2026?” L'agente legge il contratto di `resi-e-rimborsi` e chiama
`risolvi` con la misura `numero_rimborsi`, il mese 2026-09 e il mercato Italia. La pagina riporta quel valore
e il registro non segnala modifiche dopo il 31 ottobre: la risposta è **156, dalla pagina compilata il 31
ottobre 2026**.

Se dopo il 31 ottobre il database avesse registrato altri rimborsi di settembre, `risolvi` avrebbe calcolato il
valore dal database con la query del contratto, e la risposta lo direbbe.

## Gli strumenti dell'agente

| Strumento | Che cosa fa |
|---|---|
| `leggi_pagina` | Legge una pagina: solo il contratto, solo la prosa, oppure tutta |
| `risolvi` | Dà il valore di una misura dichiarata, dal testo o dal database, con fonte e data |
| `esegui_query` | Esegue una sola `SELECT`, in sola lettura, sulle tabelle che i contratti dichiarano |
| `descrivi_tabella` | Elenca le colonne di una di quelle tabelle |

Gli stessi strumenti si possono collegare a un agente qualsiasi, per esempio Claude Code, con il server MCP
[`server_mcp.py`](server_mcp.py).

## Che cosa è stato provato

Il caso di studio è il reparto e-commerce di **Velaluna**, un brand di abbigliamento inventato che vende online
in tredici paesi europei: un database di 16 tabelle con dati simulati, una wiki di 27 pagine (20 testuali e 7
con dati) e 493 domande. Claude Haiku 5.5 ha risposto a ogni domanda in otto configurazioni che differiscono
soltanto nel criterio per decidere quando scendere nei dati: 3.944 conversazioni.

| | Proposta | Senza contratto, 3 criteri |
|---|---:|---:|
| Risposte corrette | 473 su 478 | 472–476 su 478 |
| Domande risolte senza database, dove il testo bastava | 158 su 183 | 0–122 su 183 |
| Query complete eseguite sul database | 313 | 689–1.111 |
| Costo indicativo per 493 domande | 0,66 $ | 0,85–0,88 $ |
| Tempo mediano per domanda | 6,5 s | 7,9–9,3 s |

- **Correttezza**: le configurazioni si equivalgono. In questo caso le query scritte dal modello erano quasi
  sempre giuste, e il contratto non ha ridotto gli errori.
- **Costi**: il contratto riduce le query sul database, i token (circa il 30% in ingresso) e il tempo.
- **Freschezza**: il controllo serve. La configurazione con il contratto ma senza alcun controllo è la sola che
  restituisce valori superati: 8 risposte errate, contro 2–4 delle altre con il contratto.
- **Limiti**: un solo modello, il più piccolo della famiglia; una sola ripetizione; dati simulati.

Tutti i numeri vengono da [`risultati/ecommerce/`](risultati/ecommerce/). Il confronto completo, le categorie
di domande, gli errori uno per uno e il caso di base senza modello sono in [DETTAGLI.md](DETTAGLI.md).

## Il repository

| Cartella | Che cosa contiene |
|---|---|
| [`src/kbwiki/`](src/kbwiki/) | Il motore: contratti, decisione testo o database, esecuzione sicura delle query, strumenti |
| [`wiki/ecommerce/`](wiki/ecommerce/) | Le pagine della wiki del caso e-commerce |
| [`dati/`](dati/) | I database SQLite |
| [`skill/`](skill/) | La procedura data al modello |
| [`valutazione/`](valutazione/) | Domande, risposte giuste, configurazioni e programma della prova con il modello |
| [`risultati/`](risultati/) | Le conversazioni registrate e i riepiloghi |
| [`tests/`](tests/) | I test automatici |
| `wiki/v1`, `wiki/v2` | Un caso più piccolo, usato dai test del motore |

## Provarlo

Serve soltanto Python 3.9 o successivo: il codice usa la libreria standard e SQLite. I test non chiamano
nessun modello e durano meno di un minuto.

Prima di tutto vanno scompattati i due database del caso e-commerce, che sono compressi perché superano il
limite di GitHub (vedi [`dati/LEGGIMI.md`](dati/LEGGIMI.md)):

```bash
cd dati && unzip ecommerce_compilazione.sqlite.zip && unzip ecommerce_domande.sqlite.zip && cd ..
python3 -m unittest discover -s tests
```

I comandi per rifare la prova e ricalcolare i risultati dalle conversazioni registrate, senza spese, sono in
[DETTAGLI.md](DETTAGLI.md).

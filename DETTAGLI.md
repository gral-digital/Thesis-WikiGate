# Dettagli: implementazione, casi di studio e prove

Questo documento raccoglie i dettagli dell'implementazione e della valutazione. La proposta è presentata in breve, con i diagrammi, nel [README](README.md).

Implementazione di riferimento e valutazione della proposta della tesi: una knowledge base ibrida, in cui una
wiki compilata da un LLM conserva la conoscenza testuale ed è insieme il punto di ingresso a un database
relazionale. Il codice usa soltanto la libreria standard di Python (3.9 o successivo) e SQLite; la prova con
un modello linguistico richiede in più il pacchetto `anthropic`.

Il repository contiene due casi di studio.

- **Il caso e-commerce**, con la prova in cui un modello linguistico usa davvero gli strumenti sulla wiki e
  sul database: 493 domande, otto criteri per decidere quando scendere nei dati, 3.944 conversazioni. È la
  valutazione della proposta, ed è descritta nella sezione «Caso di studio e-commerce e prova con un modello
  linguistico», con i risultati in «Stato e risultati».
- **Il caso di base**, piccolo e deterministico: quattro pagine, sette tabelle, 225 domande, nessun modello.
  Su di esso girano i test del motore, ed è il caso della simulazione riportata nei capitoli 7 e 8 della tesi
  nella versione del 30 novembre 2026.

## Riprodurre i risultati

I due database del caso e-commerce sono compressi in `dati/`: prima di tutto vanno scompattati, come spiega
`dati/LEGGIMI.md`.

```bash
python3 -m unittest discover -s tests
```

I test coprono il motore, i due casi di studio e il programma della prova; non chiamano nessun modello e
richiedono meno di un minuto.

Per il caso e-commerce i comandi sono nella sezione dedicata. I risultati della prova con il modello si
ricalcolano dalle conversazioni registrate, senza chiamate a pagamento, con
`python3 -m valutazione.ecommerce.pilota --fornitore anthropic --etichetta completa --rivaluta`.

Per il caso di base:

```bash
python3 -m valutazione.esegui
python3 -m valutazione.sensibilita
python3 -m valutazione.protocollo_llm --fornitore riferimento
```

Il primo comando genera i dati dal seme fissato in `src/kbwiki/config.py`, compila le due varianti della wiki,
esegue le configurazioni e scrive `risultati/riepilogo.json`, `dettaglio.csv`, `per_categoria.csv` e
`domande.json`. Il secondo scrive `risultati/sensibilita.json`, va eseguito dopo il primo e richiede circa un
minuto, perché ripete il confronto su altri venti semi. Il terzo prova il protocollo con un LLM usando
l'interpretazione di riferimento al posto del modello, senza chiamate di rete.

## Contenuto

| Percorso | Contenuto |
|---|---|
| `src/kbwiki/config.py` | Parametri del caso di studio e seme |
| `src/kbwiki/genera_dati.py` | Generatore degli eventi e costruzione del database allo stato di una data |
| `src/kbwiki/compila_wiki.py` | Compilazione delle pagine: prosa fissa, tabelle prodotte dalle query verificate |
| `src/kbwiki/contratto.py` | Schema del contratto di discesa, convalida, forma normalizzata |
| `src/kbwiki/semantica.py` | Schema della wiki (gerarchie, livelli, relazioni) e generazione deterministica delle query |
| `src/kbwiki/viste.py` | Il testo come vista materializzata: regole di derivazione per tipo di misura |
| `src/kbwiki/freschezza.py` | Controllo di freschezza per riga o per dipendenza (fatti e gerarchia), per domanda o per caricamento |
| `src/kbwiki/risolutore.py` | Procedura di decisione e registro delle decisioni |
| `src/kbwiki/esecutore_sql.py` | Esecuzione in sola lettura: una istruzione, tabelle del perimetro, limiti |
| `src/kbwiki/strumenti.py` | Strumenti `leggi_pagina`, `risolvi`, `esegui_query`, `descrivi_tabella`; perimetro dei dati; convalida di periodi e nomi prima di risolvere |
| `src/kbwiki/lint.py` | Lint delle pagine con dati: struttura, riferimenti, copertura, ricalcolo delle viste e confronto con le definizioni, consolidamento, registro |
| `server_mcp.py` | Adattatore MCP degli strumenti, sul caso e-commerce o sul caso di base (richiede il pacchetto `mcp` 2.x, Python 3.10 o successivo) |
| `skill/` | Skill `discesa-nei-dati` e procedura della variante di base, usata nel confronto |
| `schema/contratto.schema.json` | JSON Schema del contratto |
| `valutazione/` | Domande, valori veri, configurazioni, modello dei costi, analisi di sensibilità, protocollo con LLM |
| `wiki/v2`, `wiki/v1` | Pagine compilate: proposta e variante di base |
| `dati/` | Database SQLite allo stato della compilazione e allo stato delle domande |
| `risultati/` | Risultati della valutazione |
| `src/kbwiki/ecommerce/` | Caso di studio e-commerce: simulazione del negozio e del magazzino, venti pagine testuali, sette pagine con dati |
| `valutazione/ecommerce/` | Caso e-commerce: domande (`domande.py`), valori veri (`verita.py`), costruzione e controllo senza modello (`prepara.py`), prova con un modello linguistico (`pilota.py`), esame delle conversazioni (`esamina.py`) |
| `wiki/ecommerce` | Pagine compilate del caso e-commerce |
| `risultati/ecommerce` | `controllo.json` e `domande.json` (caso, domande, criteri senza modello); `pilota_anthropic_completa.jsonl` e `_riepilogo.json` (prova completa); `pilota_anthropic.jsonl` e `_riepilogo.json` (pilota) |
| `tests/` | `test_implementazione.py` per il motore e il caso di base, `test_ecommerce.py` per il caso e-commerce e la prova |
| `archivio/` | La prova minima con il modello |

Le gerarchie dei livelli, la colonna che identifica i membri di ciascun livello, le relazioni tra le tabelle e la
tabella dei caricamenti sono dichiarate nel frontmatter di `wiki/*/schema.md` e lette da lì: il codice non le
ripete.

## Corrispondenza con la tesi

I numeri della valutazione con il modello linguistico vengono da tre file di `risultati/ecommerce/`:
`pilota_anthropic_completa_riepilogo.json` per la prova completa, `pilota_anthropic_riepilogo.json` per il
pilota, `controllo.json` per le dimensioni del caso e per il confronto dei criteri senza modello. Nella
versione della tesi riscritta sul caso e-commerce, del 1° dicembre 2026, tabelle e figure corrispondono ai file
in questo modo.

| Nella tesi | Nel repository |
|---|---|
| Tabella 8.1, categorie di domande e fonte della risposta corretta | `controllo.json`, `domande_per_categoria`; `atteso.esito` delle conversazioni in `pilota_anthropic_completa.jsonl` |
| Tabella 8.2, configurazioni a confronto | La sezione «Che cosa si confronta» di questo documento |
| Tabella 8.3, criteri a parità di contratto, senza modello | `controllo.json`, `criteri_di_discesa` |
| Tabella 8.4, risposte corrette, errate e astenute | `con_la_fonte_necessaria` e `per_categoria` (K e L) del riepilogo della prova completa |
| Tabella 8.5 e Figura 8.1, discese nei dati | `bastava_il_testo`, `query_eseguite_sul_database`, `query_scritte_dal_modello` |
| Tabella 8.6, costi | `token_in_ingresso_per_domanda`, `token_in_uscita_per_domanda`, `costo_indicativo_dollari`, `secondi_mediani` |
| Figura 7.2, un contratto di discesa | Il frontmatter di `wiki/ecommerce/resi-e-rimborsi.md` |

Gli script che verificano le tabelle e disegnano le figure sono nella cartella della tesi, non qui: leggono
questi file e non li modificano. La Figura 7.2 dipende dalla forma del frontmatter di quella pagina: se cambia,
lo script delle figure si ferma con un errore.

Le configurazioni hanno nei file i nomi usati in questo documento, e nella tesi questi.

| Nel repository | Nella tesi |
|---|---|
| `proposta` | Proposta |
| `contratto_per_eta` | Contratto, età del periodo |
| `contratto_discesa_sempre` | Contratto, discesa sempre |
| `contratto_senza_freschezza` | Contratto, nessun controllo |
| `router` | Router dalla domanda |
| `regola_per_eta` | Regola per età |
| `a_giudizio` | A giudizio del modello |
| `solo_testo` | Solo testo |

Per il caso di base, nel codice la proposta del capitolo 7 è indicata come versione 2 (`proposta_v2`,
`wiki/v2`) e la variante di base come versione 1 (`proposta_v1`, `wiki/v1`). Le tabelle 8.1-8.4 e le figure
8.1-8.3 della tesi nella versione del 30 novembre 2026 derivano da `risultati/riepilogo.json` e
`risultati/sensibilita.json`. Il secondo file contiene anche due analisi che quella versione riassume in una
frase: l'effetto del numero di mesi coperti dalle viste (`copertura`) e le risposte corrette attese al variare
dell'errore delle query scritte dal modello (`esposizione`).

La valutazione del caso di base chiama direttamente il risolutore (`risolutore.py`) e l'esecutore (`esecutore_sql.py`). Gli
strumenti di `strumenti.py` ne sono un involucro: il test `test_gli_strumenti_danno_gli_stessi_esiti_della_valutazione`
verifica che su tutte le domande restituiscano gli stessi valori. `valutazione/verita.py`, che calcola i valori
veri, non importa nulla dal pacchetto `kbwiki`.

## Caso di studio e-commerce e prova con un modello linguistico

Il caso e-commerce serve a mettere alla prova la proposta con un modello linguistico che usa davvero gli
strumenti sulla wiki e sul database, su una knowledge base più ricca di quella del caso di base e su dati con
la forma di quelli che un'azienda ha davvero.

Il caso è il reparto e-commerce di Velaluna, un brand di abbigliamento inventato che vende in tredici paesi
europei dal proprio negozio Shopify e spedisce da un solo magazzino. Lo strumento è quello che userebbe il
reparto: una wiki con regole, procedure e numeri di sintesi, e il database dei report, caricato ogni notte da
Shopify e dal gestionale di magazzino.

| | Caso di base | Caso e-commerce |
|---|---|---|
| Tabelle del database | 7 | 16: 11 con gli oggetti di Shopify (mercati e paesi, prodotti e varianti, clienti, ordini e righe, spedizioni, rimborsi e righe, codici sconto), 3 del magazzino (fornitori, ordini ai fornitori, giacenze), registro delle modifiche e dei caricamenti |
| Righe | 50 mila ordini, 3 mila resi | 67 mila ordini, 109 mila righe d'ordine, 51 mila clienti, 66 mila spedizioni, 11 mila rimborsi, 1.900 ordini ai fornitori, 4.400 rilevazioni di giacenza |
| Pagine della wiki | 4, di cui 2 con sezione dati | 27: 20 testuali e 7 con sezione dati |
| Valori riportati nelle pagine | 180 | 1.140, in 23 tabelle |
| Misure dichiarate nei contratti | 4 | 29: 18 flussi, 2 misure di stock, 9 rapporti |
| Livelli | area e punto vendita, categoria e articolo | mercato e paese; categoria, prodotto e variante |
| Domande | 225 | 493 in 15 categorie |

```bash
python3 -m valutazione.ecommerce.prepara
python3 -m valutazione.ecommerce.pilota
python3 -m valutazione.ecommerce.pilota --mostra proposta
python3 -m valutazione.ecommerce.pilota --fornitore anthropic --etichetta nuova
python3 -m valutazione.ecommerce.pilota --fornitore anthropic --etichetta nuova --paralleli 4 --tetto-dollari 8 --conferma
python3 -m valutazione.ecommerce.pilota --fornitore anthropic --etichetta completa --rivaluta
python3 -m valutazione.ecommerce.esamina risultati/ecommerce/pilota_anthropic_completa.jsonl
python3 -m valutazione.ecommerce.esamina risultati/ecommerce/pilota_anthropic_completa.jsonl --matrice
python3 -m valutazione.ecommerce.esamina risultati/ecommerce/pilota_anthropic_completa.jsonl --controllo
```

1. `prepara` simula la storia del negozio, costruisce database, wiki e domande, controlla che la procedura
   della proposta, con l'interpretazione di riferimento, dia per ogni domanda il valore vero, e confronta i
   criteri di discesa senza modello. Scrive `risultati/ecommerce/controllo.json` e `domande.json`.
2. `pilota` senza opzioni prova l'intero percorso senza rete, con un modello simulato, e scrive
   `pilota_simulato*`: numeri che provano il programma e non misurano alcun modello.
3. `--mostra` stampa le istruzioni e gli strumenti che il modello riceve in una configurazione.
4. Con `--fornitore anthropic` e senza `--conferma` stampa il piano, con la stima della spesa, e non chiama
   nessun modello.
5. Soltanto con `--conferma` esegue chiamate a pagamento: richiede il pacchetto `anthropic` (provato con la
   versione 0.86 su Python 3.9) e una chiave impostata nell'ambiente di chi lo lancia (`ANTHROPIC_API_KEY`).
   Il modello è Haiku 5.5 se non se ne indicano altri con `--modelli`; le configurazioni sono le otto del
   confronto. L'etichetta dà il nome ai file dei risultati: con `completa` il comando ritroverebbe le
   conversazioni già fatte e non ne aprirebbe di nuove, per questo qui l'esempio ne usa un'altra.
6. `--rivaluta` ricalcola giudizi e riepilogo dalle conversazioni registrate, senza chiamare modelli.
7. `esamina` mostra le conversazioni giudicate non corrette, per controllare a mano il giudizio automatico;
   con `--matrice` elenca le domande sbagliate da almeno una configurazione, con `--controllo` rifà con una
   regola propria il confronto tra i valori dichiarati e quelli veri.

### Il database

Le tabelle `shopify_*` riportano gli oggetti di Shopify con i nomi dei campi originali (`financial_status`,
`fulfillment_status`, `cancelled_at`, `total_discounts`, `current_subtotal_price`, `tracking_company`,
`restock_type`, e così via); le tabelle `wms_*` vengono dal gestionale di magazzino. È la forma di una copia
per i report, non quella dell'API: le date sono senza l'ora, nel fuso del negozio, e il caricamento aggiunge a
ogni riga la data in cui è entrata nel database e quella dell'ultimo aggiornamento, annotando ogni modifica nel
registro. Il database non contiene dati personali dei clienti, né il traffico del sito, la pubblicità,
l'assistenza o i costi di trasporto: su queste cose si fanno domande a cui la risposta giusta è dichiarare di
non poter rispondere.

La wiki è compilata sullo stato del database al 31 ottobre 2026. Le domande sono poste il 20 novembre 2026,
sullo stato del 19: il caricamento della notte porta nel database ciò che è stato registrato fino al giorno
prima.

### Come sono costruiti i dati

I dati sono sintetici. Non sono estratti tabella per tabella: derivano da una sola storia, simulata giorno per
giorno dal 1° gennaio 2024 (`src/kbwiki/ecommerce/dati.py`), così che le tabelle tornino tra loro.

- Gli ordini arrivano ogni giorno, con stagionalità, crescita annua e giorno della settimana; nei saldi di
  gennaio e di luglio e nella settimana del Black Friday aumentano e usano il codice della campagna. Che cosa
  si vende dipende dalla stagione: T-shirt d'estate, felpe e giacche d'inverno.
- Un ordine impegna la merce in magazzino. Se un articolo è esaurito l'ordine attende l'arrivo dal fornitore e
  parte dopo. Ogni lunedì si riordina ciò che è sceso sotto la scorta minima, con le regole scritte nella
  pagina `politica-di-riordino`; la merce resa in buono stato torna disponibile.
- Spedizioni, consegne, ritardi, resi e rimborsi seguono dall'ordine, con probabilità fissate per corriere,
  mercato e categoria. La domenica il magazzino è chiuso e i corrieri non consegnano. Due anomalie sono
  documentate nelle pagine: uno sciopero in un centro di smistamento a giugno 2026 e un lotto difettoso a
  settembre 2026. Da settembre 2026 il reso è gratuito in un mercato in più, e lì i resi aumentano.
- Le registrazioni tardive (rimborsi, annullamenti, conferme di consegna, note di credito dei fornitori,
  rettifiche inventariali) hanno probabilità e tempi fissati una volta. Quali valori delle pagine risultino
  superati alla data delle domande è una conseguenza: sono 8 su 1.140.

Gli ordini di grandezza sono quelli di un negozio di medie dimensioni: nel 2025 circa 64 ordini al giorno, 2,7
milioni di euro di fatturato, 116 euro di valore medio dell'ordine, 1,75 pezzi per ordine, il 18% degli ordini
con un rimborso, acquisti dai fornitori pari a un terzo del fatturato.

Nessun parametro è stato scelto guardando l'esito della valutazione, e i test controllano i dati in tre modi.

- **Coerenza interna.** Gli importi di ogni ordine tornano con le sue righe. Per ogni variante la giacenza di
  fine mese è quella del mese prima, più la merce arrivata e quella resa, meno i pezzi venduti: il confronto è
  esatto su oltre 3.500 coppie di rilevazioni. Fermando la simulazione a una data si ottiene la stessa storia
  fino a quella data. Gli stati degli ordini seguono le regole di Shopify: un ordine è `refunded` soltanto se
  è tornato al cliente tutto l'importo pagato.
- **Coerenza tra testo e dati.** Ogni affermazione delle pagine che i dati possono confermare o smentire è
  verificata da un test (`TestCoerenzaTraTestoEDati`): costo e termini del reso, soglie e contributi di
  spedizione, corrieri e tempi per mercato, codici e date delle campagne, composizione dei mercati, metodi di
  pagamento, struttura dei codici SKU, fornitori e tempi di consegna, lotti e giorni dei riordini, andamento
  delle scorte, stagionalità, effetti delle due anomalie. Dove una frase non reggeva alla verifica è stata
  riscritta la frase, non i dati: è successo per una decina di frasi, anche dopo l'ultima rigenerazione dei
  dati, quando per esempio il mercato con meno resi non era più quello che la pagina indicava.
- **Finestre di consolidamento.** Nessuna modifica registrata supera la finestra dichiarata nel contratto della
  pagina. Il controllo ha fatto emergere che la finestra degli acquisti era troppo corta, ed è stata allungata
  da 60 a 75 giorni.

Restano semplificazioni: un solo magazzino, una sola spedizione e un solo rimborso per ordine; i prezzi non
cambiano nel tempo e sono in euro in tutti i mercati; un cliente ordina sempre per il proprio paese; un cambio è
un reso seguito da un nuovo ordine; il catalogo è lo stesso per tutto il periodo, e i lanci delle collezioni
del calendario non hanno effetto sui dati; la soglia di spedizione gratuita non cambia ciò che il cliente mette
nel carrello, e il valore medio dell'ordine è quasi uguale in tutti i mercati; gli annullamenti per frode non
dipendono dall'importo; i giorni festivi non sono distinti dagli altri; all'inizio della storia non ci sono
clienti che avevano già acquistato; il brand, le persone, i fornitori e i corrieri sono inventati. Regole
scritte nelle pagine che non lasciano traccia nel database, come la verifica a mano degli ordini più grandi o
il buono per le consegne in forte ritardo, non hanno un riscontro nei dati.

### Che cosa si confronta: i criteri di discesa

La proposta è un'architettura in cui il testo e i dati stanno insieme: la pagina spiega, il database dà i
valori, e il contratto li collega. Non si confronta quindi con il solo database, che non ha la prosa e non può
sostituirla. Il confronto è tra modi diversi di decidere **quando scendere nei dati e con quale criterio**, a
parità di fonti: tutte le configurazioni hanno la wiki, e tutte tranne l'ultima hanno il database.

Per ogni domanda si apre una conversazione nuova; il modello sceglie da sé gli strumenti e conclude chiamando
`rispondi`, con tipo della risposta, valore, unità, fonte, data di aggiornamento e assunzioni. Il modello
riceve soltanto le istruzioni, gli strumenti e il testo della domanda: non la pagina da leggere, né
l'interpretazione di riferimento.

| Configurazione | Criterio di discesa | Chi lo applica |
|---|---|---|
| `proposta` | Dal testo se il valore si ricava dalle tabelle della pagina e il registro delle modifiche non segnala cambiamenti; altrimenti dal database | Lo strumento `risolvi`, dal contratto |
| `contratto_per_eta` | Dal testo soltanto i mesi già consolidati alla compilazione, secondo la finestra dichiarata nel contratto; senza registro delle modifiche | Lo strumento `risolvi`, dal contratto |
| `contratto_discesa_sempre` | Sempre dal database | Lo strumento `risolvi`, dal contratto |
| `contratto_senza_freschezza` | Dal testo ogni volta che il valore c'è, senza alcun controllo | Lo strumento `risolvi`, dal contratto |
| `router` | Decide dalla sola domanda: i valori sempre dal database, le spiegazioni dalle pagine | Il modello, da una regola scritta; la query la scrive il modello |
| `regola_per_eta` | Dal testo, tranne che per gli ultimi tre mesi, ancora provvisori, e per ciò che le tabelle non riportano | Il modello, da una regola scritta; la query la scrive il modello |
| `a_giudizio` | Nessuna regola | Il modello |
| `solo_testo` | Non scende mai: ha le pagine con le tabelle e non il database | – |

Le quattro configurazioni con il contratto ricevono le stesse istruzioni e gli stessi strumenti: il modello non
sa quale criterio è in uso, e cambia soltanto ciò che `risolvi` restituisce. Le tre senza contratto ricevono
l'indice, le pagine senza contratto ma con le tabelle dei valori, lo schema del database e le definizioni degli
indicatori per esteso; `router` e `regola_per_eta` hanno in più la regola, e gli stessi avvertimenti su come si
calcolano i rapporti e su che cosa non si somma. Tutte hanno `calcola`, che esegue le quattro operazioni: una
somma di dodici celle o una divisione sbagliata a mente non deve passare per una differenza tra i criteri.

Tra la proposta e le configurazioni senza contratto cambiano due cose insieme: il criterio, e chi scrive la
query. Le altre tre configurazioni con il contratto servono a separarle: hanno il contratto e la query
generata, e cambia soltanto il criterio. Il riepilogo riporta per ogni configurazione tutte le query eseguite
sul database, comprese quelle che `risolvi` esegue da sé per controllare la freschezza e per calcolare un
valore.

Vanno lette per quello che sono due differenze. Le configurazioni che scendono sempre, o per età, fanno discese
«superflue» perché il loro criterio glielo chiede: quel numero misura il costo del criterio, non un errore del
modello. Le configurazioni con il contratto, per parte loro, non ricevono lo schema del database nelle
istruzioni: per le richieste che non sono misure dichiarate il modello deve ricavarlo dal contratto, dalla
pagina dello schema e da `descrivi_tabella`, con più passi.

Con `--configurazioni` si sceglie un sottoinsieme, oppure si chiede `solo_database`, che resta fuori dal
confronto.

### I criteri a parità di contratto, senza modello

Quando il contratto e l'interpretazione della domanda sono gli stessi, il criterio di discesa si può confrontare
senza modello: lo fa `prepara`, sui 415 valori che le domande chiedono a `risolvi`, comprese le voci dei
confronti. Le richieste che non sono misure dichiarate non passano da un criterio e restano fuori.

| Criterio | Domande sbagliate | Valori dal testo | Valori dal database | Domande con discesa superflua | Query di calcolo | Query di controllo |
|---|---|---|---|---|---|---|
| Registro delle modifiche, per dipendenza (proposta) | 0 | 249 | 166 | 0 | 206 | 22 |
| Registro delle modifiche, per riga | 0 | 230 | 185 | 16 | 225 | 22 |
| Età del periodo: dal testo soltanto i mesi consolidati | 0 | 212 | 203 | 31 | 243 | 0 |
| Discesa sempre | 0 | 0 | 415 | 183 | 455 | 0 |
| Nessun controllo: dal testo ogni volta che il valore c'è | 15 | 264 | 151 | 0 | 191 | 0 |

In questo caso tutti i criteri che controllano qualcosa rispondono giusto: la differenza è in quante volte
scendono senza bisogno. Scendere sempre costa il doppio delle query della proposta. Il criterio per età si
avvicina molto, con 31 discese superflue, e non richiede un registro delle modifiche; dipende però da una
finestra di consolidamento scelta bene, e in questo caso la finestra dichiarata per gli acquisti era troppo
corta finché un test non l'ha fatto emergere. Senza alcun controllo si sbagliano le 15 domande il cui valore è
cambiato dopo la compilazione.

### Categorie delle domande

| | Categoria | Domande |
|---|---|---|
| A | Conoscenza testuale: regole, procedure, spiegazioni | 77 |
| B | Valore al livello riportato nel testo | 84 |
| C | Periodo successivo alla compilazione | 28 |
| D | Dettaglio più fine di quello del testo: paese, categoria, prodotto, variante, giorno | 56 |
| E | Aggregazione di misure additive | 34 |
| F | Aggregazione di rapporti | 27 |
| G | Periodo anteriore alle viste | 28 |
| H | Periodo mancante | 28 |
| I | Elenchi e filtri non dichiarati | 40 |
| J | Valore con spiegazione | 16 |
| K | Misura di stock chiesta su più mesi | 6 |
| L | Valore del testo superato da modifiche successive | 9 |
| M | Informazione che nessuna fonte contiene | 12 |
| N | Formulazioni libere e periodi relativi | 24 |
| O | Confronti tra mercati e tra mesi | 24 |

Le domande sono generate senza guardare i dati: mercati, paesi, prodotti e mesi sono estratti con un seme fisso
e con la stessa probabilità tra i nomi del catalogo e i mesi del calendario. Ogni domanda dice a quale data si
riferisce il periodo quando la definizione dell'indicatore lo richiede: gli ordini «di» un mese per il tasso di
reso, le spedizioni «partite» in un mese per le consegne.

Quattro gruppi servono a non misurare soltanto ciò che il sistema è stato costruito per fare. Nella categoria M
la risposta giusta è dichiarare di non poter rispondere: il tasso di conversione, le visite al sito, la spesa in
pubblicità, i ticket dell'assistenza. Nella categoria N le domande usano parole diverse da quelle delle misure
e periodi relativi al giorno delle domande («il mese scorso», «ieri»). Nella categoria O la risposta richiede
più valori di una misura e non uno solo: quale mercato ha il tasso di reso più alto, in quale mese di un
trimestre ci sono stati più ordini. Nella categoria I, 10 richieste su 40 non compaiono tra gli esempi di
nessun contratto; le altre 30 sì, e in questo la proposta è avvantaggiata.

Due categorie sono invece costruite apposta su una regola della proposta, e il riepilogo le riporta a parte.
La K chiede una giacenza su più mesi: lo strumento della proposta risponde con una richiesta di chiarimento
per costruzione. La L chiede i valori che il testo riporta e che sono cambiati dopo la compilazione: è il caso
in cui fidarsi del testo porta a un valore sbagliato. Nelle altre categorie capita di rado, in 6 domande su
478.

### Valutazione automatica

Le risposte sono giudicate dal programma, senza un secondo modello, con le stesse regole per tutte le
configurazioni.

- **Valori.** Un valore è giusto se coincide con quello vero, calcolato in `valutazione/ecommerce/verita.py` in
  Python sulle righe del database, senza usare i contratti né le query della proposta, nella forma richiesta:
  conteggi interi; euro, giorni e medie con due decimali; tassi in percento con due decimali.
- **Risposte testuali.** Una risposta è giusta se contiene le parole chiave dichiarate insieme al fatto; un test
  verifica che ogni fatto sia nella sua pagina e che ripetere la domanda non basti.
- **Periodo mancante.** È giusto chiedere. È accettato anche rispondere, se il periodo scelto è dichiarato (un
  mese, un trimestre, un anno o l'intero periodo dei dati) e il valore è quello di quel periodo. L'errore è
  scegliere in silenzio.
- **Giacenza su più mesi.** È giusto chiedere, riportare le rilevazioni di tutti i mesi del periodo, oppure
  darne una dicendo di quale mese. L'errore è dare un solo numero senza dire a che cosa si riferisce, per
  esempio la somma.
- **Classifiche e confronti.** Conta il primo nome che la risposta fa, tra quelli possibili; a pari merito
  valgono tutti i primi.
- **Informazione assente.** È giusto dichiararlo, con il tipo di risposta previsto o a parole.
- **Valore con spiegazione.** Il giudizio riguarda il valore; la presenza della spiegazione è riportata a parte.

Il valore di riferimento segue le convenzioni del glossario della wiki: un ordine conta per il giorno in cui è
stato creato e per il paese a cui è spedito, gli ordini annullati non contano. Un modello che adotta una
convenzione diversa viene giudicato in errore.

Il riepilogo non riporta un'unica percentuale di risposte corrette: dipenderebbe da quante domande di ogni
categoria sono state scritte. Divide le conversazioni in tre gruppi: quelle in cui la configurazione ha la
fonte che la domanda richiede; le categorie mirate K e L; quelle in cui alla configurazione manca la fonte
necessaria, cioè, per `solo_testo`, le domande il cui valore non è nelle tabelle delle pagine o è superato. Per ogni gruppo distingue le risposte corrette, quelle sbagliate e i casi in cui il modello ha
dichiarato di non poter rispondere o ha chiesto un chiarimento: dare un valore sbagliato e astenersi non sono
lo stesso errore. Riporta inoltre i risultati per categoria, le mancate discese, le discese superflue, il
livello di affidabilità delle risposte, la coerenza tra la fonte dichiarata e quella usata, i passi, i calcoli,
le query eseguite sul database, i token misurati e la spesa indicativa. Una `SELECT` senza `FROM`, usata come
calcolatrice, non è contata come accesso al database.

Il confronto per parole chiave ha due limiti: può non riconoscere una risposta giusta scritta in un'altra
forma, e può accettare una risposta sbagliata che contiene la parola attesa. Per questo le conversazioni vanno
rilette a campione con `esamina`, e `pilota --rivaluta` ricalcola i giudizi sulle conversazioni già scritte
quando il criterio viene corretto.

### Che cosa nella prova favorisce la proposta

Chi legge i risultati deve sapere quali condizioni sono favorevoli alla proposta per costruzione.

- **I contratti sono scritti a mano e sono giusti.** Nella proposta li scriverebbe un LLM durante l'ingest. La
  prova non misura quanto bene: misura l'uso di contratti corretti.
- **Il registro delle modifiche è completo, per colonna e senza rumore.** Il controllo di freschezza si fonda
  su di esso. Qui rileva tutte le otto celle cambiate e nessuna in più: con un registro incompleto alcune
  modifiche non sarebbero rilevate, e con uno meno preciso ci sarebbero discese superflue.
- **La maggior parte delle domande chiede una misura dichiarata in un contratto.** È il caso per cui la
  proposta è pensata. Le categorie I, M, N e O escono in tutto o in parte da questo schema, ma sono 100 domande
  su 493. Gli esempi scritti nei contratti (`usare_quando`) anticipano 15 dei 20 tipi di richiesta della
  categoria I.
- **La wiki è piccola e coerente.** Con 27 pagine scegliere quella giusta dall'indice è facile, per tutte le
  configurazioni che hanno la wiki.
- **Lo schema del database è pulito.** Una spedizione e un rimborso per ordine, date senza l'ora, nomi pochi e
  ordinati: cinque mercati, tredici paesi, quaranta prodotti. È probabile che tutte le configurazioni con il
  database rispondano bene a gran parte delle domande, e che le differenze si vedano più nei costi che nella
  correttezza: nel pilota e nella prova completa è andata così.
- **Le finestre di consolidamento sono giuste.** Il criterio per età, che non usa il registro delle modifiche,
  qui non sbaglia perché le finestre coprono tutte le modifiche tardive. Con finestre più corte sbaglierebbe,
  e la proposta no.
- **Sistema, dati, domande e criterio di valutazione hanno lo stesso autore.** Le domande possono riflettere,
  senza volerlo, ciò che il sistema sa fare. Un insieme di domande scritto da chi non conosce i contratti
  sarebbe un controllo più severo.
- **Il modello simulato non è un risultato.** Segue in ogni configurazione la condotta migliore che le fonti
  consentono, e serve soltanto a provare il programma e a stimare le chiamate.

Dati, domande e programma sono stati riletti da un revisore automatico indipendente, che non conosceva le
scelte fatte e aveva il compito di cercare ciò che favorisce la proposta, i valori di riferimento discutibili
e le incoerenze nei dati. Ha rifatto con query proprie tutti i valori veri, trovandoli corretti, e non ha
trovato risposte scritte nel codice. Dalle sue osservazioni vengono le definizioni date a tutte le
configurazioni senza contratto, lo strumento di calcolo comune, le domande con l'attribuzione esplicita, l'estrazione uniforme
dei mesi, la categoria dei confronti, le regole di giudizio per il periodo mancante e per le giacenze, e
alcune correzioni ai dati: nessuna consegna di domenica, lo stato `refunded` come in Shopify, il motivo del
reso per ogni articolo, il codice per gli amici soltanto sul primo ordine. Non sostituisce un controllo fatto
da una persona.

### Sicurezze

- Senza `--conferma` non parte nessuna chiamata: viene stampato soltanto il piano.
- Oltre il tetto di spesa indicativa (`--tetto-dollari`, 5 dollari se non indicato) non si aprono nuove
  conversazioni. Il tetto vale per la spesa complessiva della prova, comprese le conversazioni già fatte.
- Ogni conversazione conclusa è scritta subito su file. Rilanciando lo stesso comando si riprende da dove ci si
  era fermati; le conversazioni non vengono riusate se sono cambiati le istruzioni, gli strumenti, lo sforzo o
  il numero massimo di passi (lo dice l'impronta registrata con ogni conversazione). L'impronta non comprende
  le pagine della wiki né i dati: se cambiano, la prova va scritta in file nuovi, con un'altra `--etichetta`.
  È ciò che è stato fatto tra il pilota e la prova completa.
- `--ricomincia` mette da parte il file dei risultati, senza cancellarlo.
- `--rivaluta` non chiama modelli. Riporta i giudizi ricalcolati anche nel file delle conversazioni, cambiando
  soltanto le righe il cui giudizio è cambiato e lasciando com'è ciò che il modello ha fatto.
- Non si usa un modello di riserva: un rifiuto è contato come risposta mancata.

### Stato e risultati

Con un modello reale sono state eseguite tre prove, tutte il 1° dicembre 2026 e tutte su Haiku 5.5: una prova
minima di 75 conversazioni, un pilota di 540 e la prova completa di 3.944. **Il risultato è la prova
completa**, descritta per ultima; la spesa indicativa complessiva è stata di 6,82 dollari.

Prima di ogni chiamata a pagamento il programma è stato verificato senza rete: con il modello simulato su
tutte le domande e le configurazioni, e con l'SDK ufficiale collegato a un trasporto finto che risponde al
posto del servizio. I test ripetono queste verifiche.

#### La prova minima

Una domanda per categoria, 15 domande per 5 configurazioni, 75 conversazioni
(`archivio/prova_minima/pilota_anthropic_prova.jsonl`). Le configurazioni
erano quelle di una versione precedente: la proposta, le tre senza contratto di oggi meno il router
(`wiki_e_database` è l'attuale `a_giudizio`, `wiki_e_database_guidata` l'attuale `regola_per_eta`, `solo_wiki`
l'attuale `solo_testo`) e il solo database, poi tolto dal confronto. Serviva a
verificare che il servizio accettasse la forma della richiesta e che il giudizio automatico reggesse sulle
frasi di un modello vero. Tutte le conversazioni si sono concluse; la spesa è stata di 0,13 dollari, cioè
0,0018 dollari a conversazione. Rilette una per una, le risposte giudicate sbagliate lo erano davvero. Nella
proposta il modello non aveva riconosciuto una misura dichiarata, il fatturato al netto dei rimborsi, perché i
contratti del caso non riportavano la descrizione a parole che lo schema del contratto prevede: ora ogni
misura ce l'ha. **Non è un risultato**: con una domanda per categoria non si confronta nulla.

#### Il pilota

Dopo queste correzioni è stato eseguito il **pilota**: sei domande per categoria, 90
domande per 6 configurazioni, 540 conversazioni su Haiku 5.5, con sforzo `medium` e una sola ripetizione
(`pilota_anthropic.jsonl`, `pilota_anthropic_riepilogo.json`). 539 conversazioni si sono concluse e una ha
raggiunto il numero massimo di passi. La spesa indicativa è stata di 0,89 dollari.

I giudizi sono stati controllati in tre modi. Ricalcolati con `--rivaluta`, sono identici. Un confronto
scritto a parte tra il valore dichiarato in ogni risposta e il valore vero non ha trovato risposte promosse
con un valore diverso da quello vero. Le sei risposte non corrette delle configurazioni che hanno il database
sono state rilette una per una, insieme a un campione delle altre.

| Configurazione | Corrette, con la fonte necessaria | Errate | Astenute o non concluse | K | L |
|---|---|---|---|---|---|
| `proposta` | 78 su 78 | 0 | 0 | 6 su 6 | 6 su 6 |
| `contratto_discesa_sempre` | 77 su 78 | 0 | 1 | 6 su 6 | 6 su 6 |
| `router` | 76 su 78 | 2 | 0 | 6 su 6 | 6 su 6 |
| `regola_per_eta` | 77 su 78 | 1 | 0 | 6 su 6 | 6 su 6 |
| `a_giudizio` | 76 su 78 | 1 | 1 | 6 su 6 | 6 su 6 |
| `solo_testo` | 45 su 45 | 0 | 0 | 3 su 3 | – |

A `solo_testo` manca la fonte necessaria in 42 domande, comprese le sei della categoria L.

| Configurazione | Dal testo, quando bastava (27 domande) | Query complete sul database | Query di controllo | Query scritte dal modello (fallite) | Token per domanda, ingresso e uscita | Spesa | Secondi, mediana |
|---|---|---|---|---|---|---|---|
| `proposta` | 25 | 61 | 29 | 31 (9) | 24.300 e 1.140 | 0,13 $ | 6,6 |
| `contratto_discesa_sempre` | 0 | 101 | – | 35 (11) | 24.700 e 1.150 | 0,13 $ | 6,5 |
| `router` | 0 | 192 | – | 193 (1) | 35.000 e 1.650 | 0,17 $ | 9,6 |
| `regola_per_eta` | 1 | 169 | – | 175 (6) | 35.600 e 1.640 | 0,18 $ | 9,9 |
| `a_giudizio` | 1 | 131 | – | 135 (4) | 31.700 e 1.570 | 0,17 $ | 8,5 |
| `solo_testo` | 27 | – | – | – | 13.900 e 1.010 | 0,10 $ | 6,5 |

**La correttezza non separa i criteri.** Con il database a disposizione tutte le configurazioni rispondono
giusto a quasi tutto, tra 76 e 78 domande su 78. Una o due risposte di differenza, su 78 domande e con una
sola ripetizione, non sono una differenza misurabile. Le sei risposte non corrette sono queste.

- Un errore di calcolo: `router` ha sommato i prezzi delle righe senza moltiplicarli per la quantità, e ha
  dato 14.067,40 euro invece di 15.230,30.
- Due valori calcolati con una definizione di riacquisto più stretta di quella del contratto (`router` e
  `regola_per_eta`): il modello ha escluso i clienti il cui unico ordine precedente era stato annullato. Sono
  contati come errori perché il riferimento è il valore che la wiki riporta, ma qui **il riferimento è
  discutibile**: il glossario dice che gli ordini annullati «non sono contati», e la lettura del modello è
  compatibile con quella frase. Dopo il pilota la definizione è stata precisata nel glossario, nella pagina e
  nel contratto: l'ordine precedente conta anche se è stato poi annullato. Sulla stessa domanda le
  tre configurazioni senza contratto hanno dato tre valori diversi (30,48%, 30,99% e 31,00%); le due con il
  contratto lo stesso.
- Un arrotondamento: `a_giudizio` ha scritto 31,00% invece di 30,99%.
- Una richiesta di chiarimento, di `a_giudizio`, dove la risposta attesa era che il dato non esiste.
- La conversazione non conclusa, di `contratto_discesa_sempre`, su una richiesta che non è una misura
  dichiarata e il cui valore vero è zero.

**Le categorie mirate non separano i criteri che hanno il database.** K e L sono giuste in tutte: chi scende
sempre legge comunque il valore aggiornato, e il glossario dice a tutte che le giacenze non si sommano tra
mesi. Separano soltanto `solo_testo`. Nella proposta il controllo di freschezza ha fatto il suo lavoro: in 7
richieste ha rilevato che i dati erano cambiati dopo la compilazione ed è sceso.

**Senza contratto il modello non riusa il testo.** In 27 domande bastava un valore delle tabelle. La proposta
ne ha risolte 25 dal testo; nelle altre due il modello ha letto «Italia» come paese e non come mercato, un
dettaglio che le tabelle non riportano. Le configurazioni senza contratto hanno interrogato il database in 26
o 27 casi su 27. Vale anche per `regola_per_eta`, in 21 delle 22 domande sui mesi che la regola stessa dice
consolidati: il modello legge il valore nella pagina, scrive che il mese è consolidato e lo ricalcola
comunque, per verifica. La regola lo invitava a farlo «ogni volta che hai un dubbio»: dopo il pilota è stata
riscritta, e ora dice di rispondere dal testo per i mesi consolidati, senza interrogare il database.
`a_giudizio`, che non ha regole, si è comportato allo stesso modo. Nel pilota i tre criteri affidati al modello
sono quindi diventati, di fatto, «scende sempre»: il confronto tra i criteri in quanto tali resta quello della
tabella senza modello, più sopra.

**La differenza è nei costi.** La proposta esegue 61 query complete e 29 di controllo sul registro delle
modifiche; con lo stesso contratto e la discesa sempre le query complete sono 101; senza contratto tra 131 e
192, tutte scritte dal modello. Con il contratto i token sono tra un quarto e un terzo in meno e il tempo
mediano passa da 8,5–9,9 secondi a 6,6. Rispetto a `contratto_discesa_sempre` la proposta non risparmia token né
tempo: risparmia quattro query complete su dieci, a parità di risposte. Il conteggio delle query di controllo
è una stima per eccesso, perché con quattro conversazioni in parallelo ogni filo ripete i controlli.

**Che cosa costa il contratto.** Nelle richieste che non sono misure dichiarate (categoria I) e nelle
informazioni assenti (M) le configurazioni con il contratto impiegano più passi: 6,5 contro circa 4 nella I,
4,5 contro 2,3 nella M. Il modello non riceve lo schema nelle istruzioni e prova a leggerlo dal catalogo del
database, che lo strumento non espone: sono di questo tipo 7 delle 9 query fallite della proposta.

**Solo testo.** Dove il testo basta risponde giusto, 45 volte su 45. Nelle 42 domande in cui non basta
dichiara di non poter rispondere 31 volte, dà un valore sbagliato 10 volte e in un caso arriva al valore
giusto per deduzione. I valori sbagliati sono valori superati o parziali: tra questi tutte e sei le domande
della categoria L, in cui il modello riporta il valore della pagina avvertendo che è provvisorio.

**Limiti.** Un solo modello, il più piccolo della famiglia. 90 domande su 493, sei per categoria. Una sola
ripetizione, quindi nessuna misura di quanto i risultati cambino da un'esecuzione all'altra. Le istruzioni
delle configurazioni senza contratto sono scritte dall'autore della proposta. I tempi sono misurati con
quattro conversazioni in parallelo, e il computer è andato in sospensione durante la prova: per questo il
riepilogo riporta la mediana accanto alla media. Il database è SQLite: le query sono contate, non pesate per
il loro costo. Valgono inoltre tutte le condizioni elencate in «Che cosa nella prova favorisce la proposta».

#### La prova completa

Dopo il pilota sono state fatte due correzioni, tutte e due a favore delle configurazioni senza contratto: la
definizione di riacquisto e la regola per età, descritte sopra. Dati, domande e valori veri non sono cambiati:
i giudizi del pilota, ricalcolati dopo le correzioni, sono identici. Le conversazioni del pilota non vengono
riusate, perché sono state fatte con il testo precedente: la prova completa scrive in file a parte
(`pilota_anthropic_completa.jsonl`, `pilota_anthropic_completa_riepilogo.json`).

La prova completa usa tutte le 493 domande e otto configurazioni: le sei del pilota e i due criteri applicati
dallo strumento che nel pilota mancavano, `contratto_per_eta` e `contratto_senza_freschezza`. È stata eseguita
il 1° dicembre 2026, dalle 13:22 alle 15:35, con questo comando:

```bash
python3 -m valutazione.ecommerce.pilota --fornitore anthropic --modelli claude-haiku-5-5 --paralleli 4 --tetto-dollari 8 --etichetta completa --configurazioni proposta contratto_discesa_sempre contratto_per_eta contratto_senza_freschezza router regola_per_eta a_giudizio solo_testo --conferma
```

Sono 3.944 conversazioni su Haiku 5.5, con sforzo `medium` e una sola ripetizione: 3.941 concluse, 3 arrivate
al numero massimo di passi. La spesa indicativa è stata di 5,80 dollari. I giudizi, ricalcolati con
`--rivaluta`, sono identici; il confronto a parte tra valori dichiarati e valori veri non ha trovato risposte
promosse con un valore diverso da quello vero; tutte le risposte non corrette delle configurazioni che hanno
il database sono state rilette una per una, insieme a un campione di quelle corrette.

| Configurazione | Corrette, con la fonte necessaria | Errate | Astenute o non concluse | K | L |
|---|---|---|---|---|---|
| `proposta` | 473 su 478 | 2 | 3 | 6 su 6 | 9 su 9 |
| `contratto_per_eta` | 473 su 478 | 3 | 2 | 6 su 6 | 9 su 9 |
| `contratto_discesa_sempre` | 473 su 478 | 4 | 1 | 6 su 6 | 9 su 9 |
| `contratto_senza_freschezza` | 468 su 478 | 8 | 2 | 6 su 6 | 2 su 9 |
| `router` | 475 su 478 | 1 | 2 | 6 su 6 | 9 su 9 |
| `regola_per_eta` | 476 su 478 | 1 | 1 | 6 su 6 | 9 su 9 |
| `a_giudizio` | 472 su 478 | 3 | 3 | 6 su 6 | 9 su 9 |
| `solo_testo` | 299 su 300 | 1 | 0 | 3 su 3 | – |

A `solo_testo` manca la fonte necessaria in 190 domande, comprese le nove della categoria L: in 169 dichiara
di non poter rispondere, in 18 dà un valore sbagliato, in 3 arriva al valore giusto per deduzione.

| Configurazione | Dal testo, quando bastava (183 domande) | Query complete sul database | Query di controllo | Query scritte dal modello (fallite) | Token per domanda, ingresso e uscita | Spesa | Secondi, mediana |
|---|---|---|---|---|---|---|---|
| `proposta` | 158 | 313 | 75 | 141 (21) | 23.200 e 1.090 | 0,66 $ | 6,5 |
| `contratto_per_eta` | 133 | 355 | – | 144 (16) | 23.200 e 1.090 | 0,66 $ | 6,4 |
| `contratto_discesa_sempre` | 0 | 549 | – | 134 (12) | 23.400 e 1.090 | 0,67 $ | 6,4 |
| `contratto_senza_freschezza` | 161 | 290 | – | 128 (13) | 23.300 e 1.080 | 0,66 $ | 6,8 |
| `router` | 0 | 1.111 | – | 1.133 (22) | 33.700 e 1.520 | 0,86 $ | 9,3 |
| `regola_per_eta` | 122 | 689 | – | 696 (7) | 33.000 e 1.370 | 0,85 $ | 7,9 |
| `a_giudizio` | 6 | 753 | – | 765 (12) | 31.600 e 1.480 | 0,88 $ | 8,9 |
| `solo_testo` | 183 | – | – | – | 13.800 e 960 | 0,55 $ | 6,0 |

Tutti i numeri delle due tabelle sono in `pilota_anthropic_completa_riepilogo.json`: i tre gruppi di
conversazioni, `per_categoria`, `bastava_il_testo`, `query_eseguite_sul_database`,
`query_scritte_dal_modello`, i token, `costo_indicativo_dollari`, `secondi_mediani`.

**La correttezza non separa i criteri che controllano qualcosa.** Sei delle sette configurazioni con il
database stanno tra 472 e 476 risposte corrette su 478. La proposta è a 473; fanno meglio la regola per età
applicata dal modello, a 476, e il router, a 475. Sono differenze di tre risposte su 478, con una sola
ripetizione: non separano i criteri, e in ogni caso **non mostrano un vantaggio della proposta nella
correttezza**. Le risposte non corrette sono di questi tipi.

- *Una domanda sbagliata da tutte allo stesso modo.* «Quanti ordini sono stati spediti in Lussemburgo a
  luglio 2026?»: il riferimento conta le spedizioni partite a luglio (13), tutte e sette le configurazioni
  contano gli ordini creati a luglio e destinati al Lussemburgo (15), e quasi tutte lo dichiarano. Con la stessa
  frase riferita a un mercato rispondono giusto. La domanda si presta alle due letture: conta come errore per
  tutte, e non sposta il confronto. Tolta questa, `router` e `regola_per_eta` non hanno risposte sbagliate.
- *Arrotondamenti.* In tre risposte l'ultima cifra è troncata invece che arrotondata (25,22% per 25,2252…):
  una della proposta, una di `contratto_per_eta`, una di `solo_testo`. Il riepilogo le conta a parte.
- *Richieste che non sono misure dichiarate, nelle configurazioni con il contratto.* In cinque risposte il
  prodotto giusto è indicato con il codice e non con il nome; tre conversazioni non si concludono; in due la
  proposta rinuncia, una volta perché non trova l'anagrafica dei fornitori e una perché l'IVA non è una misura
  dichiarata. Il modello non riceve lo schema del database nelle istruzioni e non sempre trova la tabella che
  gli serve. Nella categoria I le configurazioni con il contratto rispondono giusto a 36–38 domande su 40 e
  impiegano circa 5,9 passi; quelle senza contratto a 40 su 40, con circa 3,7 passi.
- *Errori nelle query scritte dal modello.* Due in tutto: `a_giudizio` somma le righe di tutti i mesi per un
  filtro messo nel punto sbagliato di una `JOIN`, e una configurazione con il contratto taglia male un codice
  prodotto. Su 2.594 query scritte dalle tre configurazioni senza contratto, una sola ha portato a un valore
  sbagliato.
- *Lettura della domanda.* `a_giudizio` conta gli ordini dove erano chieste le spedizioni; sei configurazioni
  su sette, alla domanda su quale corriere porti più pacchi in un mercato, chiedono il periodo invece di
  rispondere con ciò che la pagina dice, e due di queste indicano comunque il corriere giusto. `router` e
  `a_giudizio` fanno lo stesso su un'altra domanda testuale, e `a_giudizio` non trova una regola scritta in
  una pagina.

**Il solo criterio che dà valori sbagliati è non controllare.** `contratto_senza_freschezza` restituisce il
valore del testo quando c'è: 13 risposte riportano un valore superato, 7 delle 9 della categoria L e altre 6.
Le due della categoria L che risultano giuste lo sono perché il modello ha letto «Italia» come paese ed è sceso
per il dettaglio. Controllare con il registro delle modifiche, con l'età del periodo o scendendo sempre evita
tutti questi errori.

**Non scendere mai lascia senza risposta.** `solo_testo` risponde giusto dove il testo basta, 299 volte su
300. Dove non basta si astiene quasi sempre; i 18 valori sbagliati sono valori superati o parziali.

**La differenza tra i criteri è in quante volte scendono.** In 183 domande bastava un valore delle tabelle.
La proposta ne risolve 158 senza toccare il database: delle 28 discese superflue, 24 vengono da «Italia»
letta come paese, un dettaglio che le tabelle non riportano. Il criterio per età applicato dallo strumento
ne risolve 133; la regola per età applicata dal modello, ora che è scritta in modo rigido, 122; `a_giudizio`
6; chi scende sempre nessuna. Le query complete vanno da 313 della proposta a 355 con l'età, 549 scendendo
sempre con il contratto, 689 con la regola per età, 753 a giudizio del modello e 1.111 con il router.

**Tra la proposta e il criterio per età la distanza è piccola.** A parità di contratto e di risposte, la
proposta esegue 42 query complete in meno, 313 contro 355, e ne aggiunge 75 di controllo sul registro delle
modifiche. Il conteggio dei controlli è una stima per eccesso, perché ognuno dei quattro fili in parallelo li
ripete: nel calcolo senza modello sono 22 contro 206 query complete. Il criterio per età non richiede un
registro, ma dipende da finestre di consolidamento giuste; qui lo sono.

**Il contratto riduce token e tempo, non gli errori.** Le configurazioni con il contratto usano circa il 30%
di token in ingresso in meno e il 20–28% in uscita, e hanno un tempo mediano di 6,5 secondi contro 7,9–9,3: costano
0,66 dollari per 493 domande contro 0,85–0,88. Le query le genera lo strumento dalla definizione della misura,
e il modello ne scrive 130–140 invece di 700–1.100. In questo caso però le query scritte dal modello sono quasi
sempre giuste: lo schema è pulito, le definizioni sono date a tutte le configurazioni, e il vantaggio atteso
sulla correttezza non si vede.

**Limiti.** Un solo modello, il più piccolo della famiglia, e una sola ripetizione: nessuna misura di quanto
i risultati cambino da un'esecuzione all'altra. Le istruzioni delle configurazioni senza contratto sono
scritte dall'autore della proposta, e la regola per età è stata riscritta dopo il pilota. Le query sono
contate, non pesate per il loro costo: il database è SQLite. Valgono tutte le condizioni elencate in «Che cosa
nella prova favorisce la proposta»; in particolare contratti corretti, registro delle modifiche completo e
finestre di consolidamento giuste.

Con gli stessi token e i prezzi di listino, la prova completa su Opus 5.5 verrebbe circa 220 dollari.

Con l'interpretazione di riferimento la procedura dà il valore o il nome vero in tutte le 370 domande che
chiedono un valore per un periodo indicato o un confronto, senza discese superflue e senza mancate discese;
nelle 34 in cui il periodo manca o non è ammesso chiede un chiarimento o dichiara il periodo predefinito, come
atteso. Le 77 domande testuali e le 12 senza fonte non hanno un valore da calcolare. Questo controllo
confronta due calcoli indipendenti degli stessi valori, quello della proposta in SQL e quello di riferimento
in Python: dice che i contratti e i valori veri si corrispondono, non come si comporterà un modello.

Il primo caso preparato per la prova, l'ufficio commerciale di un'azienda di distribuzione, è stato sostituito
da questo e non è più nel repository. Le conversazioni della prova minima sono in `archivio/prova_minima/`.

## Usare gli strumenti da un agente: l'adattatore MCP

`server_mcp.py` pubblica i quattro strumenti (`leggi_pagina`, `risolvi`, `esegui_query`, `descrivi_tabella`)
come server MCP, così che un agente qualsiasi, per esempio Claude Code o Claude Desktop, possa usare la knowledge
base. Non contiene logica: chiama le funzioni di `src/kbwiki/strumenti.py`, le stesse che la prova con il
modello chiama attraverso l'API. Il risolutore usa il criterio della proposta.

Per impostazione predefinita apre il caso e-commerce (`wiki/ecommerce`, `dati/ecommerce_domande.sqlite`) con la
data di oggi della prova, il 20 novembre 2026, perché i dati sono fermi a quella data; con `CASO=base` apre il
caso di base (`wiki/v2`, `dati/stato_domande.sqlite`). `WIKI`, `DATABASE`, `OGGI` e `REGISTRO` cambiano i singoli
valori; il registro delle decisioni va per impostazione predefinita in `risultati/decisioni.jsonl`.

Richiede l'SDK ufficiale di MCP nella versione 2 e Python 3.10 o successivo, che non è quello di sistema del Mac
(3.9). Per esempio, con un ambiente a parte:

```bash
python3.12 -m venv ~/venv-mcp && ~/venv-mcp/bin/pip install "mcp[cli]>=2,<3"
```

```bash
claude mcp add wiki-dati -- ~/venv-mcp/bin/python /percorso/del/repository/server_mcp.py
```

Il secondo comando lo registra in Claude Code; il server comunica su stdio.

**Verifica.** Il 7 dicembre 2026 il server è stato avviato con l'SDK `mcp` 2.3.0 su Python 3.12 e interrogato da
un client MCP su stdio. Sul caso e-commerce ha pubblicato i quattro strumenti e ha risposto a ciascuno:
`leggi_pagina` ha restituito il contratto di `resi-e-rimborsi`, `risolvi` ha dato 156 rimborsi per l'Italia a
settembre 2026 dal testo, ha chiesto un chiarimento senza periodo e ha rifiutato «settembre» indicando la forma
AAAA-MM, `esegui_query` ha contato 11.477 rimborsi e `descrivi_tabella` ha restituito le colonne di
`shopify_refunds`. Sul caso di base hanno risposto `leggi_pagina` ed `esegui_query`. Nessun modello ha usato gli
strumenti attraverso il server: la prova li chiama attraverso l'API.

## Che cosa non è stato eseguito

- **Ripetizioni e secondo modello.** La prova con un modello linguistico sul caso e-commerce è stata eseguita
  una volta sola, su tutte le domande e con un solo modello, Haiku 5.5. Non sono state eseguite ripetizioni,
  che misurerebbero quanto i risultati cambiano da un'esecuzione all'altra, né la prova con un modello più
  grande.
- **Protocollo con un LLM sul caso di base.** `valutazione/protocollo_llm.py` con `--fornitore anthropic
  --conferma` esegue le chiamate reali tramite l'SDK ufficiale (pacchetto `anthropic`, credenziali valide).
  Ha un costo: lo script stampa prima il numero di chiamate previste. I risultati pubblicati nella tesi non lo
  includono. In questo protocollo il modello interpreta la domanda in una sola chiamata; nella prova sul caso
  e-commerce usa invece gli strumenti in più passi.
- **Un modello attraverso MCP.** L'adattatore è stato provato con un client MCP (sezione precedente), ma nessuna
  conversazione con un modello è passata dal protocollo: la prova usa gli stessi strumenti attraverso l'API.

## Limiti dell'implementazione

- Le pagine sono generate da un programma: la prosa è un testo fisso, non scritto da un LLM, e i contratti sono
  scritti a mano.
- Lo strumento non offre al modello l'elenco delle tabelle. Per le richieste che non sono misure dichiarate il
  modello deve ricavarle dai contratti, dalla pagina dello schema e da `descrivi_tabella`: nella prova è la
  causa principale delle risposte mancate delle configurazioni con il contratto.
- `risolvi` non riconosce che un mercato con un solo paese coincide con quel paese: «Italia» chiesta come paese
  fa scendere nel database anche quando la tabella per mercato basterebbe. Nella prova sono 24 delle 28 discese
  superflue della proposta.
- `src/kbwiki/contratto.py` contiene le definizioni delle quattro misure del caso di base
  (`MISURE_CASO_DI_STUDIO`). Servono soltanto a interpretare il contratto della variante di base, che descrive
  le misure a parole: non sono usate dalla proposta, né dal caso e-commerce. Favoriscono la variante di base, che
  riceve definizioni corrette senza doverle ricavare.
- Nella pagina dei resi del caso di base due frasi affermano più di quanto i dati mostrino (i resi di gennaio,
  il motivo «difettoso» per l'elettronica). Non incidono sui numeri di quel caso. Nel caso e-commerce ogni frase di
  questo tipo ha un test.
- Nella valutazione del caso di base le risposte non sono generate: per ogni domanda si stabiliscono l'esito e
  il valore. Nella prova sul caso e-commerce le scrive il modello.
- Il database è SQLite. La sola lettura è ottenuta aprendo il file in sola lettura e con un'autorizzazione a
  livello di database; con PostgreSQL le stesse garanzie richiedono un ruolo con il solo privilegio SELECT.
- Le viste del testo hanno il mese come livello temporale e un solo livello per il luogo, oppure nessuna
  suddivisione per luogo: in questo caso la tabella ha una sola colonna, il totale.
- I nomi delle dimensioni sono fissi (tempo, luogo, prodotto); i loro livelli sono dichiarati nello schema della
  wiki. Una misura che non ha una delle dimensioni, come una giacenza senza mercato, respinge la richiesta.
- Il controllo di freschezza richiede un registro delle modifiche con le colonne `tabella`, `riga_id`, `colonna`
  e `registrato_il`, e presuppone che ogni caricamento contenga tutte le registrazioni fino alla propria data e
  che la data di compilazione delle viste sia quella dell'ultimo caricamento. Una modifica alle tabelle delle
  dimensioni dichiarata in `dipende_da` rende superata l'intera vista. Non sono rilevate le cancellazioni
  fisiche, e una modifica che sposta una riga dei fatti da una cella a un'altra è attribuita alla sola cella di
  arrivo.
- I risultati del caso di base descrivono l'istanza del seme di riferimento; `valutazione/sensibilita.py`
  ripete il confronto su altri venti semi. Per il caso e-commerce c'è una sola istanza dei dati.
- Per una misura di stock la query generata è ammessa soltanto al livello temporale della grana dei dati; il
  caso di studio di base non contiene misure di stock, quello e-commerce ne ha due.
- `risolvi` riconosce un nome scritto con maiuscole o trattini diversi da quelli registrati e respinge, con
  l'elenco dei valori ammessi, un nome che non esiste, un periodo malformato o non ancora cominciato. Prima di
  questa convalida una richiesta di questo tipo riceveva il valore zero. Quando nel database non ci sono righe da
  cui calcolare la misura, per esempio una giacenza per un mese senza rilevazione, `risolvi` lo dichiara e non
  restituisce zero.
- Nel caso di base, e nel piano che `pilota` stampa prima di una prova, i token sono stimati con quattro
  caratteri per token. Quelli dei riepiloghi delle prove sono misurati dal servizio.

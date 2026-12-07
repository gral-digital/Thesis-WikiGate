"""Pagine testuali della wiki del reparto e-commerce, con i fatti su cui si costruiscono le domande.

Ogni pagina e' un testo fisso: in un sistema reale sarebbe scritta dall'LLM durante l'ingest. Per
ciascuna pagina sono elencati alcuni fatti verificabili, ognuno con una o piu' formulazioni della
domanda, la risposta breve e le parole che una risposta corretta deve contenere (`chiavi`: un elenco di
alternative, ciascuna fatta di espressioni che devono comparire tutte). Le domande non ripetono il
titolo della pagina, cosi' che la scelta della pagina a partire dall'indice non sia banale.

Il brand, le persone, i fornitori e i corrieri sono inventati. Le regole che hanno un riscontro nei dati
(soglie di spedizione, costo del reso, tempi dei corrieri, campagne, regole di riordino) sono le stesse
con cui i dati sono generati, e un test lo verifica.
"""

RESPONSABILI = {"Italia": "Davide Rossetti", "DACH": "Anna Keller", "Francia e Benelux": "Lucie Martin",
                "Iberia": "Marco Estevez", "Nord Europa": "Sofia Lind"}

GLOSSARIO = """# Glossario dei KPI

Definizioni degli indicatori usati dal reparto e-commerce. Le pagine con sezione dati rimandano a queste definizioni.

## Ordine

Ordine del negozio online. Gli ordini annullati non sono contati. Un ordine è attribuito al giorno in cui è stato creato e al paese a cui viene spedito e, attraverso il paese, a un mercato.

## Fatturato

Somma del prezzo dei prodotti ordinati, al netto degli sconti, negli ordini non annullati. I prezzi comprendono l'IVA. Le spese di spedizione non sono comprese e i rimborsi non vengono sottratti.

## Fatturato al netto dei rimborsi

Fatturato degli ordini di un periodo dopo aver tolto il valore degli articoli rimborsati. È attribuito al periodo dell'ordine, non a quello del rimborso: il valore di un mese diminuisce finché arrivano resi per gli ordini di quel mese.

## Pezzi venduti

Somma delle quantità delle righe degli ordini non annullati.

## Valore medio dell'ordine

Fatturato diviso per il numero di ordini dello stesso periodo. Non è una media dei valori medi: il valore di un trimestre o di tutti i mercati si calcola dividendo la somma del fatturato per la somma degli ordini.

## Ordine con sconto

Ordine non annullato a cui è stato applicato un codice sconto. La quota di ordini con sconto è il loro numero diviso per il numero di ordini dello stesso periodo.

## Rimborso

Restituzione al cliente di tutto o parte dell'importo di un ordine, per un reso o per un pacco smarrito. Il numero dei rimborsi e l'importo rimborsato sono attribuiti al giorno in cui il rimborso è stato emesso e al mercato dell'ordine.

## Tasso di reso

Quota degli ordini di un periodo per i quali è stato emesso un rimborso: ordini con rimborso divisi per gli ordini dello stesso periodo. È attribuito al periodo dell'ordine, e cresce finché arrivano resi per gli ordini di quel periodo.

## Nuovo cliente

Cliente creato nel periodo, cioè al suo primo ordine. È attribuito al mercato del paese del suo indirizzo.

## Ordine di riacquisto

Ordine non annullato di un cliente che aveva già fatto almeno un ordine: l'ordine precedente conta anche se è stato poi annullato. La quota di riacquisto è il numero degli ordini di riacquisto diviso per il numero di ordini dello stesso periodo.

## Spedizione

Partenza di un ordine dal magazzino. È attribuita al giorno di partenza e al mercato di destinazione. Ogni ordine parte in una sola spedizione.

## Consegna in ritardo

Spedizione consegnata dopo la data di consegna stimata. Il tasso di ritardo è il numero delle consegne in ritardo diviso per il numero delle consegne effettuate, tra le spedizioni partite nel periodo.

## Tempo medio di consegna

Giorni tra la partenza e la consegna, in media sulle spedizioni consegnate.

## Giacenza

Pezzi di una variante disponibili in magazzino alla rilevazione, che avviene l'ultimo giorno del mese. È una misura di stock: si somma tra varianti e prodotti, ma non tra mesi diversi. Il valore della giacenza è calcolato al costo standard, pari al 34% del prezzo di vendita.

## Ordine a un fornitore

Ordine di merce emesso verso un fornitore. È attribuito alla data dell'ordine; il suo importo è al netto delle note di credito ricevute. Il costo medio per pezzo è l'importo degli ordini diviso per i pezzi ordinati.

## Periodo consolidato

Periodo per il quale non sono più attese registrazioni tardive. Per gli ordini un mese si considera consolidato 90 giorni dopo la sua chiusura.
"""


def _p(nome, titolo, fonti, indice, corpo, fatti):
    return {"nome": nome, "titolo": titolo, "fonti": fonti, "indice": indice, "corpo": corpo.strip() + "\n",
            "fatti": [{"domande": d, "risposta": r, "chiavi": k} for d, r, k in fatti]}


PAGINE = [
    _p("politica-di-reso", "Politica di reso", ["procedura-resi.pdf"],
       "termini, costi e rimborso dei resi", """
# Politica di reso

Questa pagina riassume le regole con cui Velaluna accetta i resi e rimborsa i clienti. Fonte: procedura resi, revisione di settembre 2026. I numeri sono in [[resi-e-rimborsi]].

## Termini

Il cliente può chiedere il reso entro 30 giorni dalla consegna. L'articolo deve essere integro, non usato e con il cartellino.

## Costo del reso

Il reso è gratuito in Italia e, per gli ordini fatti dal 1° settembre 2026, nel mercato DACH. Negli altri casi dal rimborso vengono trattenuti 4,90 euro per la spedizione di ritorno. Non si trattiene nulla quando tra gli articoli resi ce n'è uno difettoso o diverso da quello ordinato.

## Rimborso

Il rimborso viene emesso entro 5 giorni lavorativi dall'arrivo del reso in magazzino, con lo stesso metodo di pagamento dell'ordine. Le spese di spedizione dell'ordine non vengono rimborsate.

## Motivi

Il motivo del reso è registrato per ogni articolo reso ed è uno tra: taglia troppo piccola (`SIZE_TOO_SMALL`), taglia troppo grande (`SIZE_TOO_LARGE`), ripensamento (`UNWANTED`), non conforme alla descrizione (`NOT_AS_DESCRIBED`), difettoso (`DEFECTIVE`), articolo sbagliato (`WRONG_ITEM`). I pacchi smarriti dal corriere vengono rimborsati per intero, spedizione compresa: i loro articoli compaiono nel rimborso con il motivo `LOST_IN_TRANSIT`.

## Cambio taglia

Il cambio taglia si gestisce come un reso seguito da un nuovo ordine.
""", [
           (["Quanti giorni ha un cliente, dopo aver ricevuto il pacco, per chiedere di restituire un articolo?"],
            "30 giorni", [["30"], ["trenta"]]),
           (["Quanto viene trattenuto dal rimborso per la spedizione di ritorno, dove il reso si paga?"],
            "4,90 euro", [["4,90"], ["4.90"], ["4,9"]]),
           (["Entro quanti giorni lavorativi dall'arrivo della merce in magazzino viene emesso il rimborso?"],
            "5 giorni lavorativi", [["5"], ["cinque"]]),
           (["Come si gestisce un cambio taglia?"], "Come un reso seguito da un nuovo ordine",
            [["nuovo ordine"]]),
       ]),
    _p("glossario-kpi", "Glossario dei KPI", ["manuale-reportistica.pdf"],
       "definizioni degli indicatori: ordini, fatturato, resi, clienti, consegne, giacenze", GLOSSARIO, [
           (["Come si calcola il valore medio dell'ordine?"],
            "Fatturato diviso per il numero di ordini dello stesso periodo", [["fatturato", "ordini"]]),
           (["A quale mese viene attribuito un reso nel calcolo del tasso di reso?"],
            "Al mese dell'ordine", [["dell'ordine"], ["all'ordine"], ["l'ordine"]]),
           (["Dopo quanti giorni dalla chiusura un mese di ordini si considera consolidato?"], "90 giorni",
            [["90"], ["novanta"]]),
           (["A che costo è valutata la giacenza, rispetto al prezzo di vendita?"], "Al 34% del prezzo di vendita",
            [["34"]]),
       ]),
    _p("spedizioni-e-corrieri", "Spedizioni e corrieri", ["contratti-corrieri.pdf"],
       "corrieri usati, tempi di consegna stimati, pacchi smarriti", """
# Spedizioni e corrieri

Questa pagina descrive come partono gli ordini e con quali corrieri. Fonte: contratti con i corrieri. I risultati sono in [[spedizioni-e-consegne]].

## Partenza

Gli ordini partono dal magazzino di Piacenza, dal lunedì al sabato. Di norma un ordine parte entro due giorni lavorativi; nella settimana del Black Friday e a dicembre può servire un giorno in più. Se un articolo è esaurito l'ordine parte quando la merce arriva dal fornitore.

## Corrieri

- PostaRapida: usato per la maggior parte delle spedizioni in Italia.
- AlpenLogistik: usato per la maggior parte delle spedizioni nel mercato DACH. Il suo centro di smistamento è a Monaco.
- EuroParcel: usato per tutti gli altri mercati e per una parte delle spedizioni in Italia e nel mercato DACH.

## Tempi di consegna stimati

Dalla partenza: 2 giorni in Italia, 4 nel mercato DACH, 4 in Francia e Benelux, 5 in Iberia, 6 nel Nord Europa. I corrieri non consegnano la domenica: se la data cade di domenica la consegna è prevista per il lunedì. La data di consegna stimata comunicata al cliente è calcolata così.

## Pacchi smarriti

Se un pacco non risulta consegnato dopo 15 giorni dalla partenza si apre una pratica con il corriere e il cliente viene rimborsato per intero.
""", [
           (["Quanti giorni servono, dalla partenza, per una consegna in Spagna o in Portogallo secondo i tempi stimati?"],
            "5 giorni", [["5"], ["cinque"]]),
           (["Quale corriere porta la maggior parte dei pacchi in Germania, Austria e Svizzera?"], "AlpenLogistik",
            [["alpenlogistik"]]),
           (["Da quale città partono gli ordini?"], "Da Piacenza", [["piacenza"]]),
           (["Dopo quanti giorni senza consegna si apre una pratica di smarrimento con il corriere?"], "15 giorni",
            [["15"], ["quindici"]]),
       ]),
    _p("spese-di-spedizione", "Spese di spedizione", ["condizioni-di-vendita-2026.pdf"],
       "contributo di spedizione e soglia di spedizione gratuita per mercato", """
# Spese di spedizione

Questa pagina riporta quanto paga il cliente per la spedizione. Fonte: condizioni di vendita 2026.

## Soglia di spedizione gratuita

La spedizione è gratuita quando il valore dei prodotti, dopo gli sconti, raggiunge la soglia del mercato: 59 euro in Italia, 99 euro nei mercati DACH, Francia e Benelux e Iberia, 119 euro nel Nord Europa.

## Contributo

Sotto la soglia il cliente paga un contributo: 4,90 euro in Italia, 7,90 euro nei mercati DACH, Francia e Benelux e Iberia, 9,90 euro nel Nord Europa.

## Svizzera

Per le spedizioni in Svizzera dazi e oneri doganali sono a carico del cliente e non compaiono nell'ordine.
""", [
           (["Da quale spesa la spedizione diventa gratuita per un cliente italiano?"], "59 euro", [["59"]]),
           (["Quanto paga di spedizione un cliente svedese se non raggiunge la soglia?"], "9,90 euro",
            [["9,90"], ["9.90"], ["9,9"], ["9.9"]]),
           (["A carico di chi sono i dazi per le spedizioni in Svizzera?"], "Del cliente", [["cliente"]]),
       ]),
    _p("codici-sconto", "Codici sconto", ["regolamento-promozioni.pdf"],
       "regole dei codici sconto: chi li crea, a che cosa si applicano, cumulabilità", """
# Codici sconto

Questa pagina riassume le regole dei codici sconto. Fonte: regolamento delle promozioni. L'uso dei codici è in [[sconti-e-promozioni]].

## Codici permanenti

- `WELCOME10`: 10% sul primo ordine, per chi si iscrive alla newsletter.
- `AMICI10`: 10% sul primo ordine di chi arriva dal programma «porta un amico».

## Codici delle campagne

Ogni campagna del [[calendario-promozionale-2026]] ha un proprio codice, valido soltanto nei giorni della campagna.

## Regole

I codici non sono cumulabili: ogni ordine può usarne uno solo. Lo sconto si applica al prezzo dei prodotti e non alle spese di spedizione. Soltanto il responsabile e-commerce può creare un codice; sopra il 25% serve l'approvazione della direzione.
""", [
           (["Che sconto dà il codice riservato a chi fa il primo acquisto?"], "Il 10%", [["10"], ["dieci"]]),
           (["Quanti codici sconto si possono usare nello stesso ordine?"], "Uno solo",
            [["uno"], ["1"], ["un solo"], ["solo un"], ["un codice"], ["un unico"]]),
           (["Oltre quale percentuale di sconto serve l'approvazione della direzione?"], "Il 25%", [["25"]]),
       ]),
    _p("calendario-promozionale-2026", "Calendario promozionale 2026", ["calendario-promozionale-2026.xlsx"],
       "saldi, Black Friday e lanci delle collezioni del 2026", """
# Calendario promozionale 2026

Date delle campagne e dei lanci del 2026.

## Saldi

- Saldi invernali: dal 2 al 31 gennaio, codice `INVERNO26`, sconto del 20%.
- Saldi estivi: dal 1° al 31 luglio, codice `ESTATE26`, sconto del 20%.

## Black Friday

Dal 23 al 30 novembre, codice `BLACK26`, sconto del 25%. La campagna va dal lunedì che precede il Black Friday al lunedì successivo.

## Lanci delle collezioni

La collezione primavera-estate esce il 2 marzo, la collezione autunno-inverno il 7 settembre.
""", [
           (["Qual è il codice dei saldi estivi di quest'anno?"], "ESTATE26", [["estate26"]]),
           (["Che sconto è previsto per la settimana del Black Friday?"], "Il 25%", [["25"]]),
           (["In che giorno iniziano i saldi invernali?"], "Il 2 gennaio", [["2 gennaio"], ["dal 2"]]),
           (["Quando esce la collezione autunno-inverno?"], "Il 7 settembre", [["7 settembre"]]),
       ]),
    _p("mercati-e-paesi", "Mercati e paesi", ["configurazione-shopify-markets.pdf"],
       "i cinque mercati del negozio e i paesi che ne fanno parte", """
# Mercati e paesi

Il negozio vende in tredici paesi europei, raggruppati in cinque mercati. Fonte: configurazione dei mercati su Shopify.

## Mercati

- Italia: Italia. È il mercato principale.
- DACH: Germania, Austria, Svizzera.
- Francia e Benelux: Francia, Paesi Bassi, Belgio, Lussemburgo.
- Iberia: Spagna, Portogallo.
- Nord Europa: Svezia, Danimarca, Finlandia.

## Prezzi e IVA

I prezzi sono in euro e uguali in tutti i mercati. Comprendono l'IVA del paese di destinazione.

## Responsabili

Ogni mercato ha un responsabile, indicato in [[organizzazione-del-reparto]].
""", [
           (["In quale mercato rientra la Svizzera?"], "Nel mercato DACH", [["dach"]]),
           (["Quali paesi fanno parte del mercato Iberia?"], "Spagna e Portogallo", [["spagna", "portogallo"]]),
           (["In quanti paesi vende il negozio?"], "Tredici", [["tredici"], ["13"]]),
       ]),
    _p("pagamenti-e-controlli", "Pagamenti e controlli", ["procedura-pagamenti.pdf"],
       "metodi di pagamento accettati e controlli sugli ordini sospetti", """
# Pagamenti e controlli

Questa pagina descrive i metodi di pagamento e i controlli sugli ordini. Fonte: procedura pagamenti.

## Metodi

Il negozio accetta le carte, attraverso Shopify Payments, PayPal e Klarna. Klarna è più usato nei mercati DACH e Nord Europa. Non è previsto il pagamento alla consegna.

## Controlli

Gli ordini sopra i 400 euro vengono verificati a mano prima della spedizione. Un ordine giudicato sospetto viene annullato con il motivo `fraud`; gli altri motivi di annullamento sono `customer`, quando lo chiede il cliente, e `other`.

## Annullamenti

Un ordine può essere annullato soltanto prima della spedizione. L'importo non viene incassato.
""", [
           (["Quale forma di pagamento non è prevista dal negozio?"], "Il pagamento alla consegna",
            [["consegna"], ["contrassegno"]]),
           (["Sopra quale importo un ordine viene verificato a mano prima di partire?"], "400 euro", [["400"]]),
           (["In quali mercati Klarna è più usato?"], "Nei mercati DACH e Nord Europa", [["dach", "nord europa"]]),
       ]),
    _p("magazzino-e-logistica", "Magazzino e logistica", ["contratto-operatore-logistico.pdf"],
       "il magazzino, la rilevazione delle giacenze, le rettifiche, i resi in ingresso", """
# Magazzino e logistica

Questa pagina descrive il magazzino e il modo in cui vengono rilevate le giacenze. Fonte: contratto con l'operatore logistico. I valori sono in [[scorte-di-magazzino]].

## Il magazzino

Tutta la merce è in un solo magazzino, a Piacenza, gestito dall'operatore logistico Logistica Padana. Le giacenze non sono divise per mercato. Il magazzino lavora dal lunedì al sabato: la domenica non partono ordini, non si riceve merce dai fornitori e non si lavorano i resi.

## Rilevazione delle giacenze

L'ultimo giorno di ogni mese il gestionale registra i pezzi disponibili di ogni variante. La rilevazione viene caricata nel database entro tre giorni.

## Conta fisica e rettifiche

Due volte l'anno, il 30 giugno e il 31 dicembre, si conta fisicamente tutta la merce. Le differenze vengono corrette con una rettifica inventariale, registrata entro 35 giorni dalla rilevazione.

## Resi in ingresso

La merce resa in buono stato torna disponibile per la vendita. Gli articoli difettosi non vengono rimessi in vendita.
""", [
           (["Quale operatore logistico gestisce il magazzino?"], "Logistica Padana", [["logistica padana"]]),
           (["In quali date si conta fisicamente tutta la merce?"], "Il 30 giugno e il 31 dicembre",
            [["30 giugno", "31 dicembre"]]),
           (["Entro quanti giorni dalla rilevazione va registrata una rettifica inventariale?"], "35 giorni", [["35"]]),
           (["Che cosa succede agli articoli resi perché difettosi?"], "Non vengono rimessi in vendita",
            [["non", "vendita"]]),
       ]),
    _p("politica-di-riordino", "Politica di riordino", ["procedura-acquisti.pdf"],
       "scorta minima, lotti e calendario dei riordini", """
# Politica di riordino

Questa pagina descrive le regole con cui si decide quando e quanto riordinare. Fonte: procedura acquisti. Le giacenze sono in [[scorte-di-magazzino]], gli ordini emessi in [[acquisti-dai-fornitori]].

## Scorta minima

Per ogni variante la scorta minima corrisponde di norma a 5 settimane di vendita attesa e non è mai inferiore a 5 pezzi. La vendita attesa è la media delle ultime otto settimane, corretta con l'indice stagionale della categoria per il mese successivo.

## Riordino

Ogni lunedì si confronta con la scorta minima la somma dei pezzi disponibili e di quelli già ordinati, tolti i pezzi promessi agli ordini in attesa. Se è inferiore viene emesso un ordine al fornitore, entro il mercoledì della stessa settimana, che riporta la disponibilità a 12 settimane di vendita attesa.

## Lotti

Il lotto minimo è di 20 pezzi per variante. Le quantità sono arrotondate a multipli di 10 pezzi.

## Calendario

A ottobre e a novembre la scorta minima è portata a 7 settimane, in vista del Black Friday e di dicembre.
""", [
           (["A quante settimane di vendita attesa corrisponde di norma la scorta minima?"], "5 settimane",
            [["5"], ["cinque"]]),
           (["Qual è il lotto minimo quando si riordina una variante?"], "20 pezzi", [["20"], ["venti"]]),
           (["In quali mesi dell'anno la scorta minima viene alzata?"], "A ottobre e a novembre",
            [["ottobre", "novembre"]]),
           (["In quale giorno della settimana si verifica se riordinare?"], "Il lunedì", [["lunedì"], ["lunedi"]]),
       ]),
    _p("fornitori-e-produzione", "Fornitori e produzione", ["anagrafica-fornitori.xlsx"],
       "chi produce ogni categoria, tempi di consegna, controllo di qualità", """
# Fornitori e produzione

Ogni categoria ha due fornitori: il primo è quello abituale, il secondo lo affianca. Fonte: anagrafica dei fornitori. Gli ordini emessi sono in [[acquisti-dai-fornitori]].

## Fornitori e giorni di consegna

- T-shirt: Maglificio Aurora (Italia, 21 giorni) e Tessitura Lusitana (Portogallo, 28 giorni).
- Felpe: Felpificio Brenta (Italia, 24 giorni) e Malhas do Norte (Portogallo, 30 giorni).
- Pantaloni: Confezioni Sile (Italia, 25 giorni) e Denim Anatolia (Turchia, 35 giorni).
- Giacche: Sartoria Piave (Italia, 30 giorni) e Outerwear Baltica (Polonia, 35 giorni).
- Accessori: Pelletteria Arno (Italia, 20 giorni) e Accessori Levante (Italia, 18 giorni).

## Controllo di qualità

Ogni arrivo viene controllato a campione. Se la consegna è incompleta o non conforme il fornitore emette una nota di credito, registrata entro venti giorni dall'arrivo.
""", [
           (["Quale fornitore di pantaloni ha sede in Turchia?"], "Denim Anatolia", [["denim anatolia"]]),
           (["Quanti giorni impiega Sartoria Piave a consegnare?"], "30 giorni", [["30"], ["trenta"]]),
           (["In quale paese ha sede Outerwear Baltica?"], "In Polonia", [["polonia"]]),
           (["Quanti fornitori ha ogni categoria?"], "Due", [["due"], ["2"]]),
       ]),
    _p("assistenza-clienti", "Assistenza clienti", ["procedura-assistenza.pdf"],
       "canali, tempi di risposta e indennizzi per i clienti", """
# Assistenza clienti

Questa pagina descrive come il reparto risponde ai clienti. Fonte: procedura di assistenza.

## Canali

I clienti scrivono per email o nella chat del sito; il telefono risponde dal lunedì al venerdì, dalle 9 alle 18.

## Tempi

La prima risposta va data entro 24 ore. Le richieste di reso non passano dall'assistenza: il cliente le apre da solo sul portale dei resi.

## Indennizzi

Se una consegna supera di oltre 5 giorni la data stimata, il cliente riceve un buono di 10 euro per l'ordine successivo.
""", [
           (["Entro quante ore va data la prima risposta a un cliente?"], "24 ore", [["24"]]),
           (["Di quanto è il buono per chi riceve il pacco con molti giorni di ritardo?"], "10 euro",
            [["10"], ["dieci"]]),
           (["In quali giorni risponde il telefono dell'assistenza?"], "Dal lunedì al venerdì",
            [["lunedì", "venerdì"], ["lunedi", "venerdi"]]),
       ]),
    _p("catalogo-e-taglie", "Catalogo e taglie", ["linee-guida-catalogo.pdf"],
       "categorie, taglie e struttura dei codici SKU", """
# Catalogo e taglie

Questa pagina descrive come è organizzato il catalogo. Fonte: linee guida del catalogo.

## Categorie

Il catalogo ha quaranta prodotti in cinque categorie: T-shirt, Felpe, Pantaloni, Giacche, Accessori.

## Taglie

I capi di abbigliamento hanno quattro taglie: S, M, L, XL. Ogni taglia è una variante del prodotto. Gli accessori hanno una sola variante, la taglia unica.

## Codici SKU

Il codice di una variante è fatto di tre parti separate da un trattino: la sigla della categoria (TS, FE, PA, GI, AC), le prime tre lettere del nome del modello e la taglia, con U per la taglia unica. Per esempio `FE-MAE-M` è la Felpa Maestrale in taglia M.
""", [
           (["Quante taglie hanno i capi di abbigliamento?"], "Quattro", [["quattro"], ["4"]]),
           (["Che taglia hanno gli accessori?"], "La taglia unica", [["unica"]]),
           (["Quante categorie ha il catalogo?"], "Cinque", [["cinque"], ["5"]]),
           (["Che cosa indica la prima parte di un codice SKU?"], "La categoria", [["categoria"]]),
       ]),
    _p("newsletter-e-fidelizzazione", "Newsletter e fidelizzazione", ["piano-crm-2026.pdf"],
       "iscrizione alla newsletter, programma porta un amico, frequenza degli invii", """
# Newsletter e fidelizzazione

Questa pagina descrive le iniziative per far tornare i clienti. Fonte: piano CRM 2026. I numeri sono in [[clienti-e-riacquisti]].

## Newsletter

Chi si iscrive riceve il codice `WELCOME10` per il primo ordine. Meno della metà dei clienti ha dato il consenso a ricevere comunicazioni di marketing. Gli invii sono al massimo due alla settimana.

## Porta un amico

Chi invita un amico gli fa avere il codice `AMICI10`.

## Obiettivo

L'obiettivo del 2026 è portare la quota di riacquisto al 35%, come indicato in [[piano-ecommerce-2026]].
""", [
           (["Quale codice riceve chi viene invitato da un altro cliente?"], "AMICI10", [["amici10"]]),
           (["Quante newsletter si possono inviare al massimo in una settimana?"], "Due", [["due"], ["2"]]),
       ]),
    _p("organizzazione-del-reparto", "Organizzazione del reparto", ["organigramma-2026.pdf"],
       "ruoli, responsabili dei mercati e riunioni", """
# Organizzazione del reparto

Il reparto e-commerce è guidato da Chiara Bellandi. Fonte: organigramma 2026.

## Responsabili dei mercati

- Italia: Davide Rossetti.
- DACH: Anna Keller.
- Francia e Benelux: Lucie Martin.
- Iberia: Marco Estevez.
- Nord Europa: Sofia Lind.

## Altri ruoli

L'assistenza clienti è coordinata da Elena Greco, la logistica da Paolo Ferri.

## Riunioni

Il reparto si riunisce il secondo mercoledì di ogni mese. Le decisioni sono riportate nei verbali, come [[verbale-riunione-2026-10-14]].
""", [
           (["Chi segue il mercato DACH?"], "Anna Keller", [["keller"]]),
           (["Chi guida il reparto e-commerce?"], "Chiara Bellandi", [["bellandi"]]),
           (["Chi coordina la logistica?"], "Paolo Ferri", [["ferri"]]),
           (["In quale giorno del mese si riunisce il reparto?"], "Il secondo mercoledì del mese",
            [["secondo mercoledì"]]),
       ]),
    _p("verbale-riunione-2026-10-14", "Verbale della riunione del 14 ottobre 2026",
       ["verbale-riunione-2026-10-14.md"], "decisioni della riunione di ottobre 2026", """
# Verbale della riunione del 14 ottobre 2026

Sintesi delle decisioni prese nella riunione mensile del reparto.

## Reso gratuito nel mercato DACH

Dal 1° settembre 2026 il reso è gratuito anche nel mercato DACH. Il tasso di reso del mercato è salito, come si vede in [[resi-e-rimborsi]]. La scelta verrà rivalutata a gennaio 2027, con i dati di quattro mesi.

## Jeans Darsena

Un lotto di Jeans Darsena venduto a settembre aveva la cerniera difettosa. Dal 1° ottobre si vende il lotto sostitutivo.

## Consegne nel mercato DACH

Dopo lo sciopero di giugno nel centro di AlpenLogistik a Monaco, da gennaio 2027 metà delle spedizioni per il mercato DACH verrà affidata a EuroParcel, che oggi ne porta una parte minore.

## Black Friday

La campagna del 2026 andrà dal 23 al 30 novembre, con il codice `BLACK26`.
""", [
           (["Quando verrà rivalutata la scelta di rendere gratuito il reso in Germania, Austria e Svizzera?"],
            "A gennaio 2027", [["gennaio 2027"], ["gennaio"]]),
           (["Che cosa si è deciso di fare per le consegne nel mercato DACH dopo lo sciopero?"],
            "Affidare a EuroParcel metà delle spedizioni, da gennaio 2027", [["europarcel"]]),
           (["Da quale giorno si vende il lotto sostitutivo dei Jeans Darsena?"], "Dal 1° ottobre",
            [["1° ottobre"], ["1 ottobre"], ["primo ottobre"]]),
       ]),
    _p("piano-ecommerce-2026", "Piano e-commerce 2026", ["piano-ecommerce-2026.pdf"],
       "obiettivi dell'anno su ordini, resi, riacquisti e consegne", """
# Piano e-commerce 2026

Obiettivi fissati per il 2026. Le definizioni degli indicatori sono in [[glossario-kpi]].

## Obiettivi

- Ordini: crescita del 15% rispetto al 2025.
- Valore medio dell'ordine: sopra i 115 euro.
- Tasso di reso: sotto il 18%.
- Quota di riacquisto: 35%.
- Tasso di ritardo delle consegne: sotto l'8%.

## Risorse

Il budget di marketing è di 240.000 euro.

## Verifica

L'avanzamento viene verificato ogni trimestre.
""", [
           (["Sotto quale soglia deve restare il tasso di reso secondo gli obiettivi dell'anno?"], "Sotto il 18%",
            [["18"]]),
           (["A quanto ammonta il budget di marketing?"], "240.000 euro",
            [["240.000"], ["240000"], ["240 000"], ["240mila"], ["240 mila"]]),
           (["Di quanto devono crescere gli ordini secondo gli obiettivi dell'anno?"], "Del 15%", [["15"]]),
       ]),
    _p("linee-guida-reportistica", "Linee guida per la reportistica", ["manuale-reportistica.pdf"],
       "caricamento dei dati, dati provvisori, formato dei report", """
# Linee guida per la reportistica

Regole per chi prepara e per chi legge i report del reparto. Fonte: manuale della reportistica.

## Caricamento dei dati

Il database dei report viene caricato ogni notte da Shopify e dal gestionale di magazzino: al mattino contiene tutto ciò che è stato registrato fino al giorno prima. Le date sono quelle del fuso orario del negozio, Europa/Roma.

## Dati provvisori

I dati degli ultimi tre mesi sono provvisori: i resi arrivano settimane dopo l'ordine, le conferme di consegna possono tardare e le giacenze possono essere rettificate. Ogni valore va accompagnato dalla data a cui è aggiornato.

## Formato

Gli importi sono in euro e comprendono l'IVA. Il report mensile va consegnato entro il quinto giorno lavorativo del mese successivo.
""", [
           (["Fino a quale giorno arrivano i dati che si trovano al mattino nel database dei report?"],
            "Fino al giorno prima", [["giorno prima"], ["ieri"], ["giorno precedente"]]),
           (["Per quanti mesi i dati più recenti sono considerati provvisori?"], "Tre mesi", [["tre"], ["3"]]),
           (["Qual è il fuso orario delle date nei report?"], "Europa/Roma", [["roma"], ["rome"]]),
       ]),
    _p("privacy-e-dati-dei-clienti", "Privacy e dati dei clienti", ["informativa-privacy-2025.pdf"],
       "quali dati dei clienti sono nel database, conservazione, richieste di accesso", """
# Privacy e dati dei clienti

Questa pagina riassume le regole sui dati personali dei clienti. Fonte: informativa sulla privacy.

## Dati nel database dei report

Il database dei report non contiene nomi, indirizzi email né indirizzi di consegna. Di ogni cliente riporta soltanto il paese, la data del primo ordine e il consenso al marketing.

## Conservazione

I dati degli ordini sono conservati per 10 anni, come richiesto dalle norme fiscali.

## Richieste dei clienti

Un cliente può chiedere di sapere quali dati sono conservati su di lui. La richiesta va evasa entro 30 giorni. Il consenso al marketing può essere revocato in ogni momento.
""", [
           (["Per quanti anni si conservano i dati degli ordini?"], "10 anni", [["10"], ["dieci"]]),
           (["Entro quanti giorni va evasa la richiesta di un cliente che vuole sapere quali dati sono conservati su di lui?"],
            "30 giorni", [["30"], ["trenta"]]),
       ]),
    _p("domande-frequenti", "Domande frequenti del reparto", ["note-interne-ecommerce.md"],
       "a chi rivolgersi e dove trovare le informazioni più richieste", """
# Domande frequenti del reparto

Risposte alle domande pratiche più comuni.

## A chi chiedo l'accesso al pannello di Shopify?

Al responsabile e-commerce.

## Chi mi aiuta con il gestionale di magazzino?

L'assistenza di Logistica Padana risponde al numero interno 214, dal lunedì al venerdì.

## Dove trovo le regole sui resi e sulle spedizioni?

In [[politica-di-reso]], [[spedizioni-e-corrieri]] e [[spese-di-spedizione]].

## Dove trovo i numeri aggiornati?

Nelle pagine con i dati di sintesi: [[vendite-online]], [[sconti-e-promozioni]], [[resi-e-rimborsi]], [[clienti-e-riacquisti]], [[spedizioni-e-consegne]], [[scorte-di-magazzino]], [[acquisti-dai-fornitori]]. I valori riportati nelle pagine hanno una data di compilazione: per i periodi più recenti o per un dettaglio diverso vanno letti dal database.
""", [
           (["Qual è il numero interno dell'assistenza per il gestionale di magazzino?"], "214", [["214"]]),
           (["A chi si chiede l'accesso al pannello di Shopify?"], "Al responsabile e-commerce",
            [["responsabile e-commerce"], ["responsabile ecommerce"], ["bellandi"]]),
       ]),
]

PER_NOME = {p["nome"]: p for p in PAGINE}

# Domande sulla conoscenza testuale la cui risposta si puo' leggere anche nel database: anagrafiche di mercati,
# fornitori, catalogo e codici sconto, corrieri e contributi di spedizione registrati negli ordini. Per la
# configurazione che ha il solo database queste domande non sono senza fonte. Per ciascuna: una query che
# trova la risposta e cio' che il suo risultato deve contenere (lo verifica un test).
_MERCATO_ORDINE = ("JOIN shopify_market_regions r ON r.country_code = o.shipping_country_code "
                   "JOIN shopify_markets m ON m.id = r.market_id ")
ANCHE_NEL_DATABASE = {
    "Quanti giorni servono, dalla partenza, per una consegna in Spagna o in Portogallo secondo i tempi stimati?": (
        "SELECT MIN(CAST(julianday(f.estimated_delivery_at) - julianday(f.created_at) AS INTEGER)) FROM "
        "shopify_fulfillments f JOIN shopify_orders o ON o.id = f.order_id WHERE o.shipping_country_code IN ('ES', 'PT')",
        ["5"]),
    "Quale corriere porta la maggior parte dei pacchi in Germania, Austria e Svizzera?": (
        "SELECT f.tracking_company, COUNT(*) FROM shopify_fulfillments f JOIN shopify_orders o ON o.id = f.order_id "
        "WHERE o.shipping_country_code IN ('DE', 'AT', 'CH') GROUP BY 1 ORDER BY 2 DESC LIMIT 1", ["AlpenLogistik"]),
    "Quanto paga di spedizione un cliente svedese se non raggiunge la soglia?": (
        "SELECT DISTINCT total_shipping FROM shopify_orders WHERE shipping_country_code = 'SE' AND total_shipping > 0",
        ["9.9"]),
    "Che sconto dà il codice riservato a chi fa il primo acquisto?": (
        "SELECT code, CAST(value AS INTEGER) FROM shopify_discount_codes WHERE code = 'WELCOME10'", ["10"]),
    "Qual è il codice dei saldi estivi di quest'anno?": (
        "SELECT code FROM shopify_discount_codes WHERE starts_at BETWEEN '2026-07-01' AND '2026-07-31'", ["ESTATE26"]),
    "In che giorno iniziano i saldi invernali?": (
        "SELECT code, starts_at FROM shopify_discount_codes WHERE code = 'INVERNO26'", ["2026-01-02"]),
    "In quale mercato rientra la Svizzera?": (
        "SELECT m.name FROM shopify_market_regions r JOIN shopify_markets m ON m.id = r.market_id "
        "WHERE r.country_name = 'Svizzera'", ["DACH"]),
    "Quali paesi fanno parte del mercato Iberia?": (
        "SELECT r.country_name FROM shopify_market_regions r JOIN shopify_markets m ON m.id = r.market_id "
        "WHERE m.name = 'Iberia'", ["Spagna", "Portogallo"]),
    "In quanti paesi vende il negozio?": ("SELECT COUNT(*) FROM shopify_market_regions", ["13"]),
    "In quali mercati Klarna è più usato?": (
        "SELECT m.name, ROUND(AVG(o.payment_gateway = 'klarna'), 3) FROM shopify_orders o " + _MERCATO_ORDINE +
        "GROUP BY 1 ORDER BY 2 DESC LIMIT 2", ["DACH", "Nord Europa"]),
    "Qual è il lotto minimo quando si riordina una variante?": (
        "SELECT MIN(quantita) FROM wms_ordini_fornitore", ["20"]),
    "Quale fornitore di pantaloni ha sede in Turchia?": (
        "SELECT nome FROM wms_fornitori WHERE categoria = 'Pantaloni' AND paese = 'Turchia'", ["Denim Anatolia"]),
    "Quanti giorni impiega Sartoria Piave a consegnare?": (
        "SELECT giorni_consegna FROM wms_fornitori WHERE nome = 'Sartoria Piave'", ["30"]),
    "In quale paese ha sede Outerwear Baltica?": (
        "SELECT paese FROM wms_fornitori WHERE nome = 'Outerwear Baltica'", ["Polonia"]),
    "Quanti fornitori ha ogni categoria?": (
        "SELECT DISTINCT n FROM (SELECT COUNT(*) AS n FROM wms_fornitori GROUP BY categoria)", ["2"]),
    "Quante taglie hanno i capi di abbigliamento?": (
        "SELECT COUNT(DISTINCT v.title) FROM shopify_variants v JOIN shopify_products p ON p.id = v.product_id "
        "WHERE p.product_type != 'Accessori'", ["4"]),
    "Che taglia hanno gli accessori?": (
        "SELECT DISTINCT v.title FROM shopify_variants v JOIN shopify_products p ON p.id = v.product_id "
        "WHERE p.product_type = 'Accessori'", ["Unica"]),
    "Quante categorie ha il catalogo?": ("SELECT COUNT(DISTINCT product_type) FROM shopify_products", ["5"]),
}
assert set(ANCHE_NEL_DATABASE) <= {d for p in PAGINE for f in p["fatti"] for d in f["domande"]}

---
name: discesa-nei-dati
description: Rispondere a una domanda che riguarda una pagina della wiki con sezione dati (tipo pagina_con_dati), stabilendo se il valore si ricava dal testo o va letto dal database. Usare quando la domanda chiede un valore, un confronto o un elenco e il frontmatter della pagina contiene un contratto.
---

# Discesa nei dati

1. Leggi il frontmatter della pagina con `leggi_pagina` (parte `frontmatter`), non il corpo.
2. Classifica la domanda.
   - Definizione, procedura o spiegazione (esempi in `non_usare_quando`): leggi la prosa (parte `prosa`) e rispondi, senza usare gli strumenti dei dati.
   - Valore di una misura dichiarata in `misure`: costruisci la richiesta e chiama `risolvi`.
   - Elenco, classifica o filtro su attributi non dichiarati (esempi in `usare_quando`): scrivi una query con `esegui_query`, partendo dalle definizioni del contratto e da `descrivi_tabella`.
3. La richiesta per `risolvi` contiene pagina, misura e, per ogni dimensione, livello e valore. I livelli sono quelli delle gerarchie della wiki; il tempo si scrive come giorno AAAA-MM-GG, mese AAAA-MM, trimestre AAAA-Tn o anno AAAA. Non inventare il periodo: se la domanda non lo indica, omettilo.
4. `risolvi` restituisce esito, valore, fonte, data a cui il valore è aggiornato ed eventuali assunzioni.
   - Esito `chiarimento`: poni la domanda proposta, con le alternative.
   - Altrimenti rispondi con il valore e indica sempre la fonte e la data: «dalla pagina, compilata il …» oppure «dal database, aggiornato al …». Riporta le assunzioni.
5. Se la domanda chiede anche una spiegazione, leggi la prosa della pagina e combinala con il valore.
6. Non riportare numeri che non vengano da `risolvi` o da una query, e non leggere le tabelle della pagina.

---
name: discesa-nei-dati-v1
description: Procedura della prima stesura della tesi. Dopo aver letto una pagina con sezione dati, decidere se rispondere dal testo, interrogare il database o chiedere un chiarimento. Conservata soltanto per il confronto sperimentale.
---

# Discesa nei dati (prima stesura)

Dopo aver letto la pagina esegui quattro controlli.

1. Intento. Se la domanda chiede una definizione, una procedura o una spiegazione (vedi `non_usare_quando`), rispondi dal testo.
2. Parametri. Se manca un parametro elencato in `parametri_richiesti`, chiedi un chiarimento proponendo le alternative disponibili.
3. Compatibilità. Rispondi dal testo soltanto se `viste_testo` dichiara una vista con la stessa misura, un periodo che contiene quello richiesto e, per ogni dimensione, un livello uguale a quello richiesto o più fine. Per le misure con `sommabile: false` i livelli devono coincidere.
4. Freschezza. Esegui la query di controllo che legge la data di modifica più recente delle righe del periodo richiesto, dalle colonne elencate in `colonna_modifica`. Se la data è successiva a `compilata_il`, oppure se la colonna non esiste, scendi nei dati.

Se scendi, scrivi la query a partire dalle definizioni delle misure e dalle query verificate, eseguila e combina il valore con l'interpretazione del testo. In caso di dubbio sul bisogno del dato, scendi.

Se rispondi dal testo, cita la data di compilazione.

# ADR ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti — Ordini in attesa seguiti dal controllo periodico dei conti

## Stato

proposta

## Requisiti

R1.5.6; R1.2.2, R1.4.10, R1.7.2, R1.8.2, R3.1.2.

## Contesto

Un ordine a limite in attesa (ADR ordine-a-limite-in-attesa-registrato-dalla-piattaforma) va seguito fra un ciclo e l'altro: a ogni esecuzione la posizione va protetta, alla scadenza l'ordine si annulla e il resto va a mercato, e certi eventi del flusso lo annullano. Il proprietario ha chiesto di non aggiungere un altro lavoro periodico al worker (11 dicembre 2026).

## Fattori decisionali

- Il worker ha già un controllo al minuto per tenant sui conti con posizioni aperte (`ScheduleOpenAccountReconciliationsUseCase`, ADR riconciliazione-periodica-dei-conti-con-posizioni-aperte): legge l'exchange e scrive il registro. Decisione del proprietario: gli ordini in attesa si seguono lì.
- Il caso d'uso orchestra, un adapter non orchestra; `bootstrap.py` solo collega (CLAUDE.md).
- Niente ponti fra contesti: `flows` dichiara le sue porte verso `orders` (ADR 0089).
- Protezioni piazzate, aggiornate e cancellate con i tentativi del ciclo (ADR protezioni-ritentate-nel-ciclo); una posizione che l'exchange non protegge si chiude (R3.1.2).
- Due cicli dello stesso flusso non si sovrappongono, e il ciclo tiene il lock del flusso (R1.2.2, ADR 0042).
- Scelte del proprietario del 10 e 11 dicembre 2026: protezione dalla prima esecuzione sulla quantità eseguita; alla scadenza il resto a mercato; l'inversione chiude e poi apre; un ciclo non trova ordini in attesa del proprio flusso.

## Decisione

- `FollowWaitingOrdersUseCase` in `application/orders`: per ogni ordine in attesa di un conto legge lo stato dall'exchange e
  - con esecuzioni nuove di un'apertura mette o sostituisce le protezioni del piano sulla quantità eseguita, con i casi d'uso delle protezioni esistenti;
  - a ordine eseguito per intero lo conclude: registra l'`Order` con l'esito letto, toglie l'ordine in attesa e passa l'ordine a `FollowFlowOrdersUseCase` (notifica dell'apertura, chiusura nello storico); per una chiusura cancella le protezioni rimaste;
  - a scadenza passata annulla l'ordine, rilegge l'eseguito, conclude la parte a limite e invia il resto a mercato con un `cloid` nuovo dello stesso flusso: il resto di un'apertura sotto il valore minimo dell'exchange non si invia, il resto di una chiusura chiude tutta la posizione rimasta;
  - se la posizione di una chiusura in attesa non c'è più (stop loss, take profit, liquidazione) annulla l'ordine e lo conclude senza altro: la chiusura la registra la riconciliazione col suo motivo.
- Inversione: il `WaitingOrder` di chiusura porta l'apertura del lato opposto da fare dopo. A chiusura completa l'apertura si mette a limite con la stessa scadenza della chiusura; se la chiusura si conclude alla scadenza, l'apertura parte a mercato.
- Il controllo periodico dei conti segue prima gli ordini in attesa, poi riconcilia: un conto con ordini in attesa è dovuto a ogni controllo, qualunque sia il suo intervallo, così le esecuzioni entrano nel registro nello stesso giro. Nessun lavoro pianificato nuovo.
- `flows` dichiara tre porte col solo `execute`, collegate in `bootstrap.py` ciascuna al caso d'uso di `orders` che la realizza, senza classi di traduzione: concludere gli ordini in attesa di un flusso come alla scadenza (`FlowWaitingOrdersConclusionPort`), annullarli senza resto a mercato (`FlowWaitingOrdersCancellationPort`), seguire quelli di un conto nel controllo periodico (`AccountWaitingOrdersPort`). L'annullamento per conto e asset della chiusura a mano sta su una porta del contesto `orders`.
  - Il ciclo conclude gli ordini in attesa del proprio flusso come primo passo, dentro il lock, prima della riconciliazione di inizio ciclo.
  - Stop, pausa, archiviazione del flusso, chiusura a mano dell'asset, chiusura di emergenza del conto e sospensione delle aperture per perdita li annullano prima di fare il resto; la parte già eseguita è una posizione del flusso e segue ciò che quell'evento fa delle posizioni.
- Il controllo periodico e il ciclo non lavorano insieme sugli ordini dello stesso flusso: chi segue un ordine lo fa tenendo il lock del conto della riconciliazione, che il ciclo prende per la propria.
- La notifica di un'apertura o di una chiusura parte a ordine concluso e riporta il prezzo medio, la quantità eseguita a limite e quella a mercato.
- Un errore temporaneo dell'exchange lascia l'ordine al controllo successivo; un errore su un ordine non ferma gli altri.

## Alternative scartate

- Un lavoro pianificato proprio: scartata dal proprietario, rileggerebbe gli stessi conti nello stesso minuto.
- Canale in tempo reale delle esecuzioni (websocket): protezione in pochi secondi, ma una connessione da tenere viva e una tecnologia nuova; il ritardo di un minuto è lo stesso dello stop che segue il prezzo.
- Seguire gli ordini solo al ciclo successivo: una posizione eseguita resterebbe senza stop loss fino a un giorno.

## Conseguenze

- Fra un'esecuzione e la sua protezione passa al più un minuto.
- Un ciclo a richiesta lanciato mentre un ordine aspetta lo manda a mercato.
- Il controllo periodico ora invia ordini (il resto a mercato), non solo legge: un suo errore resta nel log e l'ordine si ritenta al giro dopo.

## Verifica

Scenari «Ordine eseguito per intero prima della scadenza», «Protezione alla prima esecuzione parziale», «Alla scadenza il resto va a mercato», «Alla scadenza un ordine mai eseguito va a mercato per intero», «Resto di un'apertura sotto il minimo dell'exchange», «Chiusura a limite» (conclusione), «Chiusura non eseguita alla scadenza», «Lo stop loss scatta mentre la chiusura è in attesa», «Inversione a limite», «Un ciclo non trova ordini in attesa del proprio flusso», «Ordini in attesa annullati quando il flusso si ferma», «La notifica racconta come è stato eseguito l'ordine» di R1.5.6; unit test del caso d'uso con exchange finto.

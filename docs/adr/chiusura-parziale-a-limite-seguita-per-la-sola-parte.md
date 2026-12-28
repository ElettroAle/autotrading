# ADR chiusura-parziale-a-limite-seguita-per-la-sola-parte — La chiusura parziale a limite si segue per la sola parte

- Stato: proposta (28 dicembre 2026)
- Requisiti: Bug 869; R5.4.1, R1.5.6
- Sostituisce: in ADR ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti, «il resto di una chiusura chiude tutta
  la posizione rimasta» e «per una chiusura cancella le protezioni rimaste», per le chiusure di una parte; il resto
  resta valido
- Collegate: ADR chiusura-parziale-in-percentuale, ADR ordine-a-limite-in-attesa-registrato-dalla-piattaforma
- Verifica: prova

## Contesto e problema

Con l'esecuzione a limite (R1.5.6) una chiusura diventa un ordine in attesa sul book, seguito da
`FollowWaitingOrdersUseCase`. L'ordine in attesa non sa se chiude tutta la posizione o una parte (R5.4.1): alla
scadenza `_rest_order` manda a mercato `position.closing_order`, cioè tutta la posizione rimasta, e `_Parts.closes`
considera chiusa la posizione appena il book ha preso tutto l'ordine. Una chiusura del 30% scaduta o eseguita sul book
chiude così tutta la posizione o la registra come chiusa, e cancella le protezioni.

## Fattori decisionali

- ADR chiusura-parziale-in-percentuale: una chiusura di una parte prende quella parte, arrotondata al passo, o tutta la
  posizione quando il resto varrebbe meno del minimo dell'exchange; dopo una chiusura parziale eseguita le protezioni
  restano; nello storico delle posizioni chiuse entra solo la chiusura totale; il PnL della parte è realizzato.
- `ExecuteFlowOrdersUseCase` già distingue a mercato una chiusura parziale (`FlowOrdersOutcome.partial`).
- CLAUDE.md: la regola vive in un solo punto; nessuna duplicazione fra il percorso a mercato e quello a limite.

## Opzioni considerate

### 1. L'ordine in attesa porta se chiude una parte, salvato con l'ordine

- Pro: il controllo periodico, che gira fuori dal ciclo, sa cosa seguire senza ricalcolare dalla posizione.
- Contro: una colonna nuova su `waiting_orders`, con migrazione.

### 2. Si deduce confrontando la dimensione dell'ordine con la posizione al momento del controllo

- Contro: la posizione cambia (stop loss, take profit, altre esecuzioni) fra il piazzamento e la scadenza: la deduzione
  sbaglia proprio nei casi da proteggere.

## Esito della decisione

Scelta: **opzione 1**.

- `WaitingOrder` porta se la chiusura è di una parte (campo booleano, falso per aperture e chiusure totali);
  `waiting_orders` ha la colonna corrispondente, con migrazione che dà «chiusura totale» alle righe esistenti.
- `ExecuteFlowOrdersUseCase` lo imposta quando mette a limite la chiusura di una parte, con la stessa regola che a
  mercato decide `partial` (la parte arrotondata, o tutta la posizione quando il resto sarebbe sotto il minimo: in quel
  caso la chiusura è totale).
- Alla conclusione di una chiusura di una parte non eseguita per intero, va a mercato solo ciò che manca della parte
  (`left_after`), reduce-only e arrotondato al passo; tutta la posizione solo se il resto della posizione varrebbe meno
  del minimo dell'exchange (stessa regola, in un solo punto del domain, riusata dai due percorsi); niente se ciò che
  manca vale meno del minimo.
- Una chiusura di una parte eseguita (sul book, a mercato o in due tempi) non chiude la posizione: le protezioni
  restano, nello storico delle posizioni chiuse non entra nulla, il PnL della parte è realizzato e attribuito al flusso
  come nel percorso a mercato; la notifica è quella della chiusura parziale. Un'inversione non usa mai una chiusura
  parziale.
- Una chiusura totale si segue come oggi.

## Conseguenze

- Una migrazione additiva; nessun cambio per i flussi senza chiusura parziale o senza esecuzione a limite.
- Scenari nuovi in R5.4.1 (worker) per la chiusura parziale a limite eseguita, scaduta con una parte eseguita, scaduta
  con il resto sotto il minimo.
- Unit test di dominio e del caso d'uso per ogni ramo.

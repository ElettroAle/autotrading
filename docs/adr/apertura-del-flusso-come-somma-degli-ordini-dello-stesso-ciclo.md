# ADR apertura-del-flusso-come-somma-degli-ordini-dello-stesso-ciclo — Apertura del flusso come somma degli ordini dello stesso ciclo

## Stato

proposta; il fattore «un flusso apre e chiude una posizione per intero» sostituito dall'ADR
chiusura-parziale-in-percentuale (26 dicembre 2026)

## Requisiti

Bug 818; R1.5.6, R1.7.2.

## Contesto

`FlowOpeningsPort.last_opening(flow_id, asset)` dà l'apertura ancora aperta di un flusso su un asset, da cui le
registrazioni delle chiusure (agente, protezioni, fuori dalla piattaforma, a mano, stop del flusso) e lo stop che segue
il prezzo prendono margine, prezzo e istante di apertura e commissioni (ADR 0055). `SqlAlchemyFlowOpeningsAdapter` la
legge come il solo ordine di apertura eseguito più recente. Con l'esecuzione a limite un'apertura può concludersi in
due `Order`: la parte a limite e, scaduta l'attesa, il resto a mercato con un `cloid` nuovo e la stessa origine
(`OrderSource`, stesso flusso e stesso ciclo; ADR ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti). La
posizione chiusa riporta allora i soli numeri del resto.

## Fattori decisionali

- Un flusso apre e chiude una posizione per intero e ha al più una posizione per asset (R1.4.4): le aperture eseguite
  dello stesso ciclo su un asset sono una posizione sola.
- La porta e i suoi chiamanti non cambiano: la correzione vive nell'adapter che legge gli ordini (nessuna duplicazione,
  CLAUDE.md).
- `PositionOpening` porta già margine, prezzo, istante e ciclo dell'apertura e commissioni: i valori aggregati entrano
  nella stessa forma.
- Il modo di riconoscere le parti di un'apertura non è scritto in nessuna regola: deciso qui.

## Decisione

- `SqlAlchemyFlowOpeningsAdapter.last_opening` trova l'ordine di apertura eseguito più recente del flusso sull'asset,
  poi legge tutti gli ordini di apertura eseguiti (`FILLED`, `PARTIALLY_FILLED`, non `reduce_only`) dello stesso flusso,
  asset, ciclo (`cycle_planned_at`) e direzione, e li riassume in un solo `PositionOpening`:
  - margine: somma di quantità eseguita per prezzo medio diviso la leva di ciascuno;
  - prezzo: media dei prezzi medi ponderata sulla quantità eseguita;
  - commissioni: somma;
  - istante: la prima esecuzione; ciclo: quello comune; leva e direzione: quelle dell'ordine più recente.
- Un ordine senza ciclo (`cycle_planned_at` nullo) resta un'apertura a sé, come oggi.
- Il riassunto è una funzione privata pura della cartella, provata senza database; l'integrazione su PostgreSQL prova la
  lettura con due ordini dello stesso ciclo e con aperture di cicli diversi.

## Alternative scartate

- Registrare la parte a limite e il resto in un solo `Order`: le due parti sono due ordini sull'exchange con due
  `cloid`, e lo storico degli ordini deve mostrarle entrambe (R1.5.7).
- Riassumere nei casi d'uso delle chiusure: cinque chiamanti ripeterebbero la stessa regola.
- Raggruppare per finestra di tempo invece che per ciclo: il resto parte alla scadenza, a una distanza che dipende dal
  tempo di attesa configurato.

## Conseguenze

- La posizione chiusa riporta margine, prezzo di apertura e commissioni dell'intera apertura; il PnL percentuale sul
  margine torna corretto.
- Una lettura in più per apertura, sugli stessi indici del flusso e dell'asset.

## Verifica

Scenari del Bug 818 come blocco Regola sotto R1.7.2; unit test della funzione di riassunto; integrazione dell'adapter
su PostgreSQL.

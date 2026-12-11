# ADR conto-riletto-e-stato-dopo-lo-stop-e-l-archiviazione-del-flusso — Conto riletto e stato del flusso dopo lo stop e l'archiviazione

## Stato

proposta

## Requisiti

Bug 812, Bug «Lo stato di un flusso archiviato mostra le posizioni del flusso che ne ha preso gli asset»; R1.1.5, R1.1.6, R1.6.2, R1.7.2.

## Contesto

Visto in dev l'11 dicembre 2026 sui flussi «Studio 12» e «Studio 13», fermati e archiviati subito dopo.

- L'esecuzione della chiusura allo stop entra nel registro solo alla riconciliazione successiva del conto (ADR 0063). Il controllo periodico (`ReconcileOpenAccountsUseCase`) guarda solo i conti dei flussi che tengono il conto (`FlowStatus.holds_account`): archiviato il flusso, nessuno rilegge il conto finché un altro flusso non lo usa. Nel frattempo i totali del flusso restano senza la chiusura; quando il conto viene riletto l'esecuzione entra, perché l'ordine di chiusura porta il flusso (`PlatformOrder.flow_id`).
- Lo stato di un flusso archiviato elenca come sue le posizioni aperte sul conto sui suoi asset: quando un altro flusso prende quegli asset, il flusso archiviato mostra le posizioni dell'altro e il loro risultato non realizzato nel proprio valore.

## Fattori decisionali

- ADR 0063: il registro si scrive solo con `RecordAccountExecutionsUseCase`, leggendo ciò che è nuovo.
- ADR riconciliazione-periodica-dei-conti-con-posizioni-aperte: il controllo periodico legge un conto solo se all'ultima lettura i flussi avevano posizioni aperte e l'intervallo è trascorso; nessun limite di richieste consumato a vuoto.
- Decisione del proprietario dell'11 dicembre 2026: nessun nuovo lavoro periodico nel worker.
- Lo stop gira nel processo `api`, la riconciliazione nel `worker`: una riconciliazione chiamata dallo stop chiederebbe una porta e un endpoint interno nuovi.
- ADR 0124: un flusso archiviato non tiene più capitale né asset sul conto.

## Decisione

- **Conto riletto dopo l'archiviazione.** `ReconcileOpenAccountsUseCase` raggruppa per conto i flussi che appartengono al conto fuori dalla bozza (`Flow.belongs_to`), non solo quelli che lo tengono. La regola «posizioni aperte all'ultima lettura e intervallo trascorso» resta l'unica a decidere: dopo stop e archiviazione l'ultima lettura ha ancora posizioni aperte, il controllo rilegge il conto una volta, le esecuzioni della chiusura entrano nei totali, la lettura nuova non ha posizioni e il conto non viene più letto. Nessun lavoro pianificato nuovo, nessuna porta nuova. Il ritardo massimo è l'intervallo di riconciliazione del conto, come per uno stop loss eseguito fra i cicli.
- **Stato di un flusso che non tiene il conto.** Un flusso archiviato non ha posizioni aperte: il suo stato riporta nessuna posizione, margine e risultato non realizzato zero, e il valore dai soli totali del registro. La regola sta nel domain, dove lo stato del flusso sceglie le posizioni del conto che gli appartengono; la lettura del conto non si fa per un flusso che non lo tiene.
- La stessa regola vale per ogni lettura che attribuisce al flusso le posizioni del conto per asset (stato, elenco dei flussi, classifica, statistiche): si corregge nel punto unico che le attribuisce, non lettura per lettura.

## Alternative scartate

- Riconciliare il conto dentro lo stop: porta ed endpoint interni nuovi fra `api` e `worker` per un ritardo di pochi minuti che il controllo periodico già copre.
- Riconciliare all'archiviazione: stesso costo, e lascerebbe scoperto il flusso fermato su un conto senza altri flussi se il controllo non lo guardasse.
- Attribuire le posizioni dello stato per ordine anziché per asset: cambierebbe ADR 0063; non serve per questo difetto.

## Conseguenze

- Un conto senza più flussi in uso viene riletto ancora una volta dopo l'ultima chiusura, poi mai più.
- Un flusso archiviato mostra il risultato finale stabile, qualunque flusso usi poi i suoi asset.

## Verifica

Unit test di `ReconcileOpenAccountsUseCase` (conto di un flusso archiviato con posizioni all'ultima lettura: riletto; senza posizioni: non letto) e dello stato di un flusso archiviato con posizioni di un altro flusso sugli stessi asset; scenari dei due Bug.

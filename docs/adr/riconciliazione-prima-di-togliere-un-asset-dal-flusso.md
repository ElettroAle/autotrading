# ADR riconciliazione-prima-di-togliere-un-asset-dal-flusso — Il conto si riconcilia prima di togliere un asset, e l'asset atteso dal registro non si toglie

- Stato: proposta (16 dicembre 2026)
- Requisiti: Bug 834; R1.1.3
- Collegate: ADR 0063 (registro delle esecuzioni), ADR 0064 e 0075 (blocco su posizione diversa), ADR
  chiusure-dei-flussi-con-il-flusso-nell-ordine, ADR incasso-dei-profitti
- Verifica: prova

## Contesto e problema

`ModifyFlowUseCase` rifiuta di togliere un asset solo se il conto mostra una posizione aperta su di esso. Una chiusura
manuale (dashboard o strumento MCP `close_position`) toglie la posizione dal conto subito, ma la sua esecuzione entra
nel registro solo alla riconciliazione successiva e, per l'ADR chiusure-dei-flussi-con-il-flusso-nell-ordine, va al
flusso che in quel momento ha l'asset. Su dev il 16 dicembre 2026 lo studio ha chiuso CRV a mano su «Studio 14» e
«Studio 16» e lo ha tolto dagli asset un minuto dopo: alla riconciliazione l'esecuzione è risultata non attribuita, il
registro di ciascun flusso aspetta ancora lo short CRV e i due flussi sono in pausa per posizione diversa. Va deciso
come la modifica degli asset resta coerente con il registro.

## Fattori decisionali

- Decisione del proprietario (21 novembre 2026, ADR chiusure-dei-flussi-con-il-flusso-nell-ordine): la chiusura
  manuale dalla dashboard resta un ordine senza flusso, attribuito al flusso che ha l'asset.
- `.claude/rules/context-flows.md` riga 54: il registro si scrive solo con `RecordAccountExecutionsUseCase`, una volta
  sola per riga.
- ADR incasso-dei-profitti: l'API fa scrivere il registro di un conto chiedendo al worker di eseguire
  `RecordAccountExecutionsUseCase` (`LedgerRecordingPort`), perché solo il worker legge le esecuzioni.
- R1.1.3: la modifica che lascerebbe una posizione che nessun flusso segue è rifiutata.
- Proprietario, 16 dicembre 2026 («Ok procedi»): il Bug si corregge.

## Opzioni considerate

1. **Riconciliare il conto prima di togliere un asset e rifiutare se il registro aspetta ancora una posizione.**
   `ModifyFlowUseCase`, quando la modifica toglie asset a un flusso che tiene il conto, chiede la scrittura del
   registro (`LedgerRecordingPort.record`), poi rifiuta con `AssetWithOpenPositionError` sia gli asset con una
   posizione sul conto sia quelli con una posizione attesa dai totali del flusso (`FlowLedgerPort.totals_of`).
   - Pro: una chiusura già eseguita entra nel registro mentre l'asset è ancora del flusso; nessuna regola cambia.
   - Contro: la modifica degli asset aspetta una chiamata al worker e fallisce se il conto non si legge.
2. Chiusura manuale con il flusso nell'ordine: chiude il caso alla radice, ma cambia la decisione del proprietario
   del 21 novembre 2026. Scartata.
3. Solo rifiuto sui totali, senza riconciliare: nessuna chiamata al worker, ma l'utente deve aspettare il controllo
   periodico del conto prima di poter togliere l'asset. Scartata per l'esperienza.

## Esito della decisione

Scelta: **opzione 1**. Usa la stessa scrittura del registro dell'incasso, non cambia l'attribuzione e copre anche
un'esecuzione non ancora pubblicata dall'exchange: finché il registro aspetta la posizione l'asset resta del flusso.
Gli errori del worker (`FlowAccountNotFoundError`, `FlowLedgerIncompleteError`, `FlowExchangeUnavailableError`)
rifiutano la modifica con il loro motivo. Una bozza, che non tiene il conto, non riconcilia.

### Conseguenze

- Uguale dalla dashboard e dallo strumento MCP `modify_flow`, che usano lo stesso caso d'uso.
- Il motivo del rifiuto resta «posizione aperta sull'asset da togliere: CRV».
- I flussi già bloccati non si sanano qui: Bug 835.

## Prove

- Scenario in R1.1.3: «Un asset chiuso a mano e tolto subito resta nei totali del flusso» e «Un asset atteso dal
  registro non si toglie».
- Unit test di `ModifyFlowUseCase` (riconciliazione chiesta solo quando si tolgono asset da un flusso che tiene il
  conto; rifiuto per posizione attesa; errore del worker propagato).

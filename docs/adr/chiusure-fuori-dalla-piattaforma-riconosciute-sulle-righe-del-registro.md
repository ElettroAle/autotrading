# ADR chiusure-fuori-dalla-piattaforma-riconosciute-sulle-righe-del-registro — Chiusure fuori dalla piattaforma riconosciute sulle righe del registro dopo la lettura precedente

## Stato

proposta

## Requisiti

Bug 825; R1.6.2, R1.7.2, R3.1.2.

## Contesto

`ReconcileAccountUseCase` registra prima le esecuzioni nuove del conto (`RecordAccountExecutionsUseCase`), poi
confronta la lettura precedente del conto con quella di adesso: una posizione di un flusso aperta prima e sparita ora
è chiusa fuori dalla piattaforma, salvo che fra le esecuzioni ci sia un ordine della piattaforma sull'asset
(`_closed_outside` in `domain/flows/account_reconciliation.py`). Le esecuzioni guardate sono però solo quelle che
questa riconciliazione ha appena registrato (`recorded`). Più riconciliazioni dello stesso conto girano insieme
(fine ciclo, controllo periodico dei conti con posizioni aperte, cicli di flussi diversi dello stesso conto): se una
ha già registrato le esecuzioni della chiusura ma non ha ancora salvato la sua lettura, l'altra vede la posizione
aperta nella lettura precedente, sparita ora, e nessuna esecuzione nuova, e registra una seconda chiusura col motivo
«chiusa fuori dalla piattaforma», risultato 0 e prezzo di apertura (Studio 2, 4 dicembre 2026).

## Fattori decisionali

- Il saldo atteso si spiega già con tutte le righe del registro dopo la lettura precedente, chiunque le abbia
  registrate (ADR saldo-atteso-dalle-righe-del-registro-dopo-la-lettura-precedente): il caso d'uso le legge già
  (`FlowLedgerPort.recorded_after`) e le righe portano `platform_order`.
- Il registro si scrive una volta sola e da una sola via (ADR 0063); la correzione non tocca chi scrive.
- La correzione resta nel domain, provata da unit test puri, senza meccanismi di esclusione nuovi fra processi.
- La scelta fra righe del registro ed esclusione delle riconciliazioni non è scritta in nessuna regola: decisa qui.

## Decisione

- `AccountReconciliation` decide le chiusure fuori dalla piattaforma sulle esecuzioni registrate da questa
  riconciliazione **più** le righe del registro dopo la lettura precedente (`ledger` già passato a
  `AccountReconciliation.of`): una posizione sparita con un ordine della piattaforma sull'asset in una qualunque di
  queste esecuzioni non è chiusa fuori.
- Il risultato, le commissioni e l'istante di una chiusura fuori vera si calcolano dalle esecuzioni fuori dalla
  piattaforma dello stesso insieme, così due riconciliazioni concorrenti danno lo stesso esito.
- Le chiusure per protezione (`_closed_by_protection`) restano sulle sole esecuzioni registrate da questa
  riconciliazione: le righe del registro non conservano la protezione eseguita, e una sola riconciliazione registra
  quelle esecuzioni.

## Alternative scartate

- Escludere le riconciliazioni dello stesso conto con un advisory lock PostgreSQL: un lock in più tenuto durante le
  letture dall'exchange, che rallenta i cicli di tutti i flussi del conto, per un caso che le righe del registro già
  risolvono.
- Salvare la lettura nella stessa transazione che registra le esecuzioni: unirebbe due porte e due adapter con
  responsabilità diverse.

## Conseguenze

- Una posizione chiusa dal ciclo entra nello storico una volta sola, qualunque riconciliazione giri insieme.
- Una chiusura vera fuori dalla piattaforma nella stessa finestra di un ordine della piattaforma sull'asset resta non
  riconosciuta, come oggi nella stessa riconciliazione.

## Verifica

Scenari del Bug 825 come blocco Regola in `R1.6.2-movimenti-non-attribuibili` (worker); unit test di
`AccountReconciliation` con la chiusura nelle righe del registro e non fra le esecuzioni appena registrate.

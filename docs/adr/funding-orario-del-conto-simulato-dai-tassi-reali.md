# ADR funding-orario-del-conto-simulato-dai-tassi-reali — Funding orario del conto simulato dai tassi reali di Hyperliquid

## Stato

proposta

## Requisiti

R6.3.5; R6.3.2, R1.6.3.

## Contesto

Il conto simulato (`SqlAlchemySimulatedExchangeAdapter`) restituisce la finestra delle esecuzioni sempre senza
funding (`funding=()`), quindi i flussi sul simulato non pagano né incassano il funding che il mercato vero regola ogni
ora. Il giro del worker `SettleSimulatedPositionsUseCase` legge già il mercato vero per ogni asset con posizioni
simulate aperte e lo passa al simulato di ogni tenant (`SimulatedSettlementPort.settle`), e prima esegue gli ordini a
limite sugli scambi reali letti una volta per asset da un istante (`TradedRangePort`, ADR
ordini-a-limite-del-simulato-eseguiti-sugli-scambi-reali).

## Fattori decisionali

- Nessun nuovo lavoro periodico nel worker: il funding entra nel giro che già regola le posizioni simulate.
- L'exchange simulato ha porte di lettura del mercato separate dalle operazioni del conto (ADR
  exchange-simulato-con-porte-di-lettura-e-scrittura): la lettura dei tassi è una porta di `orders` realizzata
  dall'adapter Hyperliquid, la sequenza sta nel caso d'uso, il simulato riceve i tassi già letti.
- Hyperliquid pubblica il tasso di ogni ora per asset (`fundingHistory` dell'endpoint info, in sola lettura, mainnet);
  un pagamento vale dimensione per prezzo per tasso, pagato dai long col tasso positivo.
- Il registro attribuisce il funding al flusso che ha la posizione, come per il conto vero (ADR 0063): basta che la
  finestra delle esecuzioni del simulato lo restituisca.
- Nessun nuovo tentativo verso Hyperliquid (`tech-hyperliquid.md`): un tasso non letto si legge al giro successivo.
- Prezzo del pagamento e margine toccato non sono scritti in nessuna regola: decisi qui.

## Decisione

- Nuova porta `FundingRatePort` in `application/orders/ports.py`: `hourly_rates(coin, since, until)` dà i tassi
  orari pubblicati dell'asset nell'intervallo, ciascuno col suo istante; la realizza nella cartella `hyperliquid/` lo stesso
  adapter che già realizza `MarketReaderPort` e `TradedRangePort` per il giro, con `fundingHistory`, gli errori sono quelli già dichiarati per la lettura del mercato.
- `SimulatedSettlementPort` dà per ogni asset con posizioni aperte l'ora più vecchia ancora da regolare
  (`funding_due_since()`) e riceve i tassi letti e il mercato del giro (`settle_funding(rates, markets)`).
- `SettleSimulatedPositionsUseCase`, nello stesso giro e prima di regolare le posizioni, legge i tassi una volta per
  asset dall'ora più vecchia fra i tenant fino a ora e li passa al simulato di ogni tenant. Un asset i cui tassi non si
  leggono resta da regolare al giro successivo, dalla stessa ora.
- Il simulato tiene per ogni posizione l'ultima ora regolata (all'apertura, l'istante di apertura). A ogni ora piena
  dopo di essa per cui c'è il tasso pubblicato applica `-segno × dimensione × prezzo × tasso` (segno +1 long, −1
  short) col prezzo di mercato del giro, muove il saldo virtuale e scrive il pagamento nella propria storia, che
  `since()` restituisce come `FundingPayment` nella finestra delle esecuzioni. Le ore regolate si spostano in avanti
  nella stessa transazione: nessuna ora due volte, nessuna persa.
- Il funding muove il saldo virtuale del conto, non il margine isolato della posizione: il prezzo di liquidazione non
  cambia.
- La regola del pagamento è del domain (`domain/orders/simulation`), provata da unit test puri.

## Alternative scartate

- Prezzo dell'ora dalla candela oraria: una lettura in più per asset e per ora; il giro della pianificazione dei
  cicli (`CyclePolling`) gira molte volte in un'ora e il suo prezzo è a pochi minuti dall'ora.
- Funding tolto dal margine isolato come sul mercato vero: cambierebbe a ogni ora il prezzo di liquidazione delle
  posizioni simulate per importi di centesimi.
- Tasso corrente da `metaAndAssetCtxs` al posto dello storico: dopo un fermo del worker le ore mancate non avrebbero il
  loro tasso.

## Conseguenze

- I flussi sul simulato pagano e incassano il funding nel registro e nei totali, come sul conto vero.
- Una lettura pubblica di Hyperliquid per asset con posizioni simulate solo nei giri dopo un'ora piena.
- Il prezzo del pagamento è quello del giro che lo regola, non quello esatto dell'ora: differenza di qualche minuto.

## Verifica

Scenari di `R6.3.5-funding-sul-conto-simulato` (worker); unit test della regola del pagamento e del caso d'uso;
integrazione del simulato su PostgreSQL e dell'adapter Hyperliquid su una risposta registrata.

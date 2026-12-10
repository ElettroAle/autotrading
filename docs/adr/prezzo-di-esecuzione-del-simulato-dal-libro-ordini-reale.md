# ADR prezzo-di-esecuzione-del-simulato-dal-libro-ordini-reale — Prezzo di esecuzione del conto simulato dal libro ordini reale

## Stato

proposta

## Requisiti

R6.3.3; R6.3.2, R4.2.3.

## Contesto

Il motore del simulato (`SimulatedExecution`, `domain/orders/simulation/`) esegue un ordine al prezzo corrente (`Market.mid_price`) mosso dello slippage dell'installazione, 0,1% se non dichiarato. Lo studio ha misurato sul libro ordini di Hyperliquid uno slippage di circa 0,015% per un ordine da 1.000 dollari: il valore fisso costa ai flussi sul simulato molte volte il vero. Il proprietario ha chiesto il 10 dicembre 2026 che lo slippage del simulato venga dal libro ordini reale.

`Market` arriva al simulato dal caso d'uso, che lo legge da `MarketReaderPort.market(coin)`; lo stesso metodo serve al regolamento periodico delle posizioni simulate, che legge il mercato di ogni asset con una posizione aperta a ogni giro, e all'aggiornamento delle protezioni.

## Fattori decisionali

- L'ADR exchange-simulato-con-porte-di-lettura-e-scrittura (accettata) fissa «prezzo di esecuzione = prezzo corrente con slippage configurabile». Il requisito R6.3.3, chiesto dal proprietario, cambia quel solo punto: questa ADR lo dichiara superato per gli ordini a mercato quando il mercato porta il libro; il resto di quella ADR resta.
- Un adapter non riceve porte: il libro arriva al simulato dentro ciò che il caso d'uso gli passa già, il `Market`.
- Il caso d'uso non distingue un conto simulato da uno vero (stessa ADR): legge il mercato allo stesso modo per ogni exchange.
- Il regolamento periodico non deve fare una richiesta in più per asset a ogni giro: il libro si legge solo dove sta per partire un ordine.
- Il motore serve anche al replay (R4.2.3), dove un libro non c'è.
- Le fonti di mercato e la lettura del mercato del simulato leggono la rete reale (R2.3.11, `.claude/rules/tech-hyperliquid.md`); `l2Book` pesa 2 nel limite di 1200 al minuto dell'exchange.
- Dove nessuna regola copre (forma del libro nel domain, che cosa accade oltre i livelli letti), decide questa ADR.

## Decisione

- `domain/orders/market_depth.py`: `MarketDepth`, dataclass frozen con i livelli in acquisto e in vendita (prezzo e quantità, dal migliore in poi), e il metodo che dà il prezzo medio di un ordine di un lato e di una quantità; la quantità oltre i livelli si esegue al prezzo dell'ultimo livello mosso contro l'ordine da uno `Slippage` ricevuto. Un lato senza livelli non dà prezzo.
- `Market` porta `depth: MarketDepth | None = None`.
- `MarketReaderPort` ha un secondo metodo, `order_market(coin)`: lo stesso `Market` di `market(coin)` con il libro letto ora. Lo chiamano i casi d'uso nel punto in cui leggono il mercato per inviare un ordine a mercato (`OpenPositionUseCase`, `CloseExchangePositionUseCase`, le aperture e le chiusure di `ExecuteFlowOrdersUseCase`); regolamento, protezioni e sola lettura restano su `market(coin)`.
- L'adapter Hyperliquid del mercato realizza `order_market` leggendo il libro pubblico dell'asset con l'SDK (`l2Book`) insieme ai dati che legge già; un libro che non arriva o ha un'altra forma è `OrderExchangeUnavailableError`, come ogni lettura del mercato.
- `SimulatedExecution` calcola il prezzo di un ordine a mercato così: se il mercato porta il libro e il lato che serve ha livelli, il prezzo medio dato da `MarketDepth`, con lo slippage dell'installazione per la parte oltre i livelli; altrimenti il prezzo corrente mosso dello slippage dell'installazione, come oggi. In entrambi i casi il prezzo non va oltre il prezzo corrente mosso dello scostamento che l'ordine accetta.
- Le chiusure per stop loss e take profit del regolamento periodico ricevono un mercato senza libro e restano sullo slippage dell'installazione.
- L'exchange vero ignora il libro, come già ignora il `Market` nell'invio dell'ordine.

## Alternative scartate

- Abbassare il solo valore configurato dell'installazione: un numero unico non distingue un asset liquido da uno sottile né un ordine piccolo da uno grande, che è ciò che lo studio deve misurare.
- Leggere il libro in ogni `market(coin)`: una richiesta in più per ogni asset a ogni giro del regolamento.
- Una porta separata per il libro, chiamata dal simulato: un adapter non riceve porte.
- Slippage come parametro del conto simulato: una scelta dell'utente in più, e resta un numero fisso.

## Conseguenze

- I flussi sul simulato pagano lo slippage del libro reale al momento dell'ordine: più basso del fisso sugli asset liquidi, più alto su quelli sottili o per ordini grandi.
- Ogni ordine a mercato, anche su un exchange vero, costa una lettura leggera in più del libro.
- Stop loss e take profit del simulato restano prudenti (slippage dell'installazione); il replay non cambia.
- L'ADR exchange-simulato-con-porte-di-lettura-e-scrittura è superata nel solo punto del prezzo di esecuzione degli ordini a mercato.

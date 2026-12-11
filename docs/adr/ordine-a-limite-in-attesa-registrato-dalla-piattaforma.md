# ADR ordine-a-limite-in-attesa-registrato-dalla-piattaforma — Ordine a limite in attesa registrato dalla piattaforma

## Stato

proposta

## Requisiti

R1.5.6; R0.3.3, R0.3.4, R1.5.5, R1.6.1, R3.1.2.

## Contesto

Oggi un ordine nasce e finisce dentro il ciclo: `ExecuteFlowOrdersUseCase` lo invia a mercato, lo registra una volta con l'esito letto dall'exchange (R0.3.4) e protegge la posizione. Un ordine a limite resta sull'exchange dopo la fine del ciclo: serve un tipo che lo descriva, una porta per metterlo, leggerlo e annullarlo, e un posto dove la piattaforma ricordi ciò che le serve per seguirlo.

## Fattori decisionali

- Gli ordini passano dal contesto `orders`; `flows` non parla con l'exchange (`.claude/rules/context-flows.md`).
- Un'esecuzione è del flusso del suo ordine: l'attribuzione passa dal `cloid` degli ordini registrati (`PlatformOrdersPort`, ADR 0063). Un ordine in attesa deve essere noto alla piattaforma dal momento dell'invio, o le sue esecuzioni risulterebbero non attribuibili.
- L'esito registrato è quello letto dall'exchange, mai quello atteso (R0.3.4).
- Nessuna liquidità propria: lo stato del flusso viene dall'exchange e dal registro (ADR 0063). Il margine di un ordine in attesa non è una posizione sull'exchange: è l'unico dato che la piattaforma deve aggiungere di suo.
- Porte dell'exchange divise fra lettura del mercato e operazioni del conto (ADR exchange-simulato-con-porte-di-lettura-e-scrittura): ogni exchange, simulato compreso, realizza le stesse porte.
- Scelte del proprietario del 10 dicembre 2026: prezzo al miglior livello del proprio lato, senza inseguire il libro; solo esecuzione da chi offre liquidità; se rifiutato perché incrocerebbe il libro si rimette una volta.

## Decisione

- `domain/orders` ha `LimitOrder` (asset, direzione, quantità, prezzo, `reduce_only`, `ClientOrderId`) e `WaitingOrder`: l'ordine a limite con conto, origine (`OrderSource`), leva, scadenza, quantità eseguita finora e, per un'apertura, il piano di protezione (`ProtectionRequest`) da applicare alle esecuzioni. Il prezzo è il miglior prezzo in acquisto del libro per un acquisto e il miglior prezzo in vendita per una vendita, da `Market.depth`, arrotondato alle regole di prezzo del mercato; la quantità di un'apertura si calcola su quel prezzo.
- `OrderExchangePort` ha tre metodi nuovi: mettere un ordine a limite che accetta solo l'esecuzione da chi offre liquidità (l'exchange che lo rifiuta perché incrocerebbe il libro solleva `ExchangeRejectedOrderError`), leggere lo stato di un ordine a limite per `cloid` (quantità eseguita, prezzo medio, commissioni, ancora sul libro oppure no) e annullarlo (un ordine che l'exchange non ha più vale come annullato). L'adapter Hyperliquid li realizza con l'ordine `Alo`, la ricerca per `cloid` e la cancellazione per `cloid`. L'adapter del simulato rifiuta l'ordine a limite con un messaggio dell'exchange finché R6.3.4 non lo realizza.
- `WaitingOrderRepositoryPort` in `application/orders/ports.py`, realizzata in `sqlalchemy/` su una tabella nuova `waiting_orders` del tenant (row level security): aggiunge, elenca per conto e per flusso, aggiorna la quantità eseguita, toglie. `PlatformOrdersPort` riconosce anche i `cloid` degli ordini in attesa, col loro flusso.
- `ExecuteFlowOrdersUseCase` riceve nel comando l'esecuzione del flusso e il tempo di attesa. A limite: una chiusura o un'apertura dell'agente diventa un `WaitingOrder` messo sull'exchange e salvato, senza protezione finché non c'è un'esecuzione; un rifiuto per libro incrociato rimette l'ordine una volta al prezzo riletto, il secondo rifiuto si registra come `Order` rifiutato. La leva si imposta prima dell'invio come oggi. Gli aggiornamenti del piano (`FlowUpdate`) non cambiano. `FlowOrdersOutcome` porta gli ordini in attesa, e la registrazione del ciclo li mostra «in attesa» con prezzo e scadenza.
- A ordine concluso la piattaforma registra un `Order` con lo stesso `cloid` e l'esito letto dall'exchange; `OrderRequest` porta il prezzo limite (assente per un ordine a mercato) e `OrderStatus` ha `CANCELLED` «annullato» per un ordine annullato senza esecuzioni. La conclusione è della ADR ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti.
- Lo stato del flusso (R1.6.1) elenca gli ordini in attesa (asset, lato, apertura o chiusura, prezzo, quantità, quantità eseguita, scadenza) e toglie dalla liquidità disponibile il margine della parte non eseguita delle aperture in attesa (valore non eseguito diviso la leva). Ogni lettura che usa la liquidità del flusso (riduzione del capitale, incasso) vede lo stesso numero.
- Le chiusure che non decide l'agente (protezioni, stop che segue il prezzo, comando manuale, stop del flusso, emergenza, incasso) restano a mercato: non passano da questo ramo.

## Alternative scartate

- Registrare subito un `Order` «in attesa» e aggiornarlo: un `Order` si scrive una volta con il suo esito (R0.3.4); la riga che cambia nel tempo è un'altra cosa e ha una tabella sua.
- Ordine a limite normale (`Gtc`): se il libro si sposta fra lettura e invio viene eseguito subito con la commissione di chi prende liquidità; scartata dal proprietario.
- Tenere gli ordini in attesa solo sull'exchange e rileggerli da lì: la piattaforma perderebbe piano di protezione, scadenza e flusso, che l'exchange non conserva.

## Conseguenze

- Fra l'invio e la prima esecuzione il flusso ha margine impegnato senza posizione: lo si vede nello stato.
- Finché la ADR ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti non è integrata nessuno conclude un ordine in attesa: fra le due integrazioni nessun flusso va configurato a limite.
- Il simulato rifiuta gli ordini a limite fino a R6.3.4.

## Verifica

Scenari «Apertura long messa al miglior prezzo in acquisto», «Apertura short messa al miglior prezzo in vendita», «Chiusura a limite» (invio), «L'exchange rifiuta l'ordine perché il prezzo incrocerebbe il libro», «Il margine di un'apertura in attesa è impegnato», «Gli ordini in attesa nello stato del flusso», «Le chiusure di protezione restano a mercato», «Un flusso a mercato non cambia» di R1.5.6; unit test del domain; test di integrazione del repository; unit test dell'adapter Hyperliquid sull'SDK finto (nessun test manda ordini sulla testnet: ADR test-testnet-con-ordini-cancellati).

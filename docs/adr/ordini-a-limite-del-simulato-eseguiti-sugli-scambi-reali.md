# ADR ordini-a-limite-del-simulato-eseguiti-sugli-scambi-reali — Ordini a limite del simulato eseguiti sugli scambi reali

## Stato

proposta

## Requisiti

R6.3.4; R6.3.2, R6.3.3, R1.5.6.

## Contesto

Il conto simulato rifiuta gli ordini a limite (ADR ordine-a-limite-in-attesa-registrato-dalla-piattaforma). Un flusso a limite sul simulato deve dire ciò che accadrebbe sul mercato vero: l'ordine si esegue solo se uno scambio reale ha superato il suo prezzo. Il proprietario ha chiesto di non aggiungere un lavoro periodico al worker e ha scelto le candele da un minuto come lettura degli scambi (11 dicembre 2026).

## Fattori decisionali

- Il worker ha già un giro al minuto che chiude le posizioni simulate sui prezzi reali (`SettleSimulatedPositionsUseCase`, ADR exchange-simulato-con-porte-di-lettura-e-scrittura): legge il mercato una volta per asset e per giro.
- Un adapter non riceve porte e non orchestra: la lettura del mercato reale la fa il caso d'uso e la passa al simulato (CLAUDE.md); il simulato sta nella cartella `sqlalchemy/`, il mercato reale nella cartella `hyperliquid/`.
- Il prezzo di un ordine a mercato del simulato viene già dal libro ordini reale passato alla porta con il mercato (ADR prezzo-di-esecuzione-del-simulato-dal-libro-ordini-reale).
- Le regole di esecuzione del simulato stanno nel domain (`domain/orders/simulation`).
- Le fonti e le letture del mercato si provano su risposte registrate, senza chiamate dal vivo (ADR fonti-provate-su-risposte-registrate).

## Decisione

- Il simulato accetta l'ordine a limite e lo tiene in attesa nel proprio libro (`SimulatedBook`), in una tabella propria dei conti simulati, con l'istante dell'invio e l'istante fino a cui gli scambi reali sono già stati guardati. Il margine di un'apertura in attesa è impegnato dall'invio e torna disponibile all'annullamento.
- `OrderExchangePort.place_limit_order` riceve anche il mercato letto dal caso d'uso per fissare il prezzo, col libro ordini, come l'ordine a mercato: il simulato rifiuta l'ordine che incrocerebbe il libro (acquisto al miglior prezzo in vendita o sopra, vendita al miglior prezzo in acquisto o sotto) con lo stesso messaggio dell'exchange vero, così la rimessa già prevista vale anche qui. L'adapter dell'exchange vero non usa il mercato: decide l'exchange.
- Gli scambi reali si leggono con una porta nuova del contesto `orders`, `TradedRangePort`: minimo e massimo scambiati di un asset da un istante, e l'istante fino a cui la lettura è completa. La realizza l'adapter Hyperliquid con le candele da un minuto del mercato pubblico mainnet, in sola lettura.
- Contano solo le candele intere successive all'invio: la candela in cui cade l'invio si scarta, perché non distingue gli scambi precedenti. L'esecuzione arriva quindi con un ritardo fino a due minuti, mai in anticipo.
- Il giro esistente del simulato, prima di chiudere le posizioni, per ogni asset con ordini in attesa legge l'intervallo scambiato dall'istante meno recente già guardato e lo passa al simulato. Un acquisto si esegue se il minimo è sotto il suo prezzo, una vendita se il massimo è sopra; uno scambio esattamente al prezzo non esegue. L'esecuzione è per intero, al prezzo dell'ordine, con la commissione di chi offre liquidità. Nessun lavoro pianificato nuovo.
- La commissione di chi offre liquidità arriva al simulato dalla stessa sorgente di quella a mercato.
- Se la lettura fallisce l'ordine resta in attesa e l'istante già guardato non avanza: il giro dopo rilegge dallo stesso punto.
- Un ordine che può solo ridurre la posizione si annulla da solo quando la posizione non c'è più (stop loss, take profit, liquidazione, chiusura a mercato).
- `limit_order_state` e `cancel_limit_order` del simulato rispondono dal suo libro; un ordine annullato non si esegue più.

## Alternative scartate

- Lista degli scambi recenti dell'exchange: precisa al singolo scambio, ma copre solo gli ultimi scambi e con un asset molto scambiato un minuto di giro ne perde.
- Canale in tempo reale degli scambi: una connessione da tenere viva e una tecnologia nuova per un ambiente di prova.
- Eseguire quando il prezzo medio tocca il prezzo dell'ordine: ottimista, l'ordine vero sarebbe in coda.
- Un lavoro pianificato proprio: scartato dal proprietario.

## Conseguenze

- Il simulato a limite è prudente: esecuzione ritardata fino a due minuti e mai su uno scambio al prezzo esatto; un flusso a limite sul simulato sottostima le esecuzioni rispetto al mercato vero.
- Esecuzione sempre per intero: il simulato non produce esecuzioni parziali.
- Il giro al minuto fa una lettura in più per ogni asset con ordini in attesa.

## Verifica

Scenari di R6.3.4; unit test del domain del simulato e del caso d'uso con mercato finto; unit test dell'adapter Hyperliquid su risposte registrate delle candele; test di integrazione dell'adapter del simulato e della migrazione.

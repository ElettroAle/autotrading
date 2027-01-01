# ADR stop-delle-quote-sull-exchange-e-sorvegliati — Ogni quota nella direzione della posizione ha il suo stop sull'exchange

- Stato: proposta (1 gennaio 2027)
- Requisiti: US 907 R1.1.10, Task 911
- Collegate: ADR ordini-di-protezione-sull-exchange (superata in parte per gli asset condivisi),
  quote-dei-flussi-su-un-asset-condiviso
- Verifica: scenari e prove unitarie, integrazione con Hyperliquid testnet

## Contesto e problema

Le protezioni di oggi coprono tutta la posizione dell'asset e sono una per asset. Le quote hanno stop diversi, anche
in direzioni opposte; il proprietario ha deciso (1 gennaio 2027) che sull'exchange lo stop copre solo le quantità di
chi ha uno stop.

## Fattori decisionali

- Protezione attiva a piattaforma ferma, attribuzione certa al flusso, nessuno stop per chi non lo ha.

## Opzioni considerate

1. **Un ordine di protezione per quota, per la sua quantità**, sulle quote nella direzione della posizione del conto
   fino a esaurirla; le altre sorvegliate dalla piattaforma.
2. Un solo stop complessivo al livello più vicino, tutto il resto sorvegliato: lo scatto va ridistribuito.
3. Tutto sorvegliato dalla piattaforma: nessuna protezione a piattaforma ferma.

## Esito della decisione

Scelta: **opzione 1**, per stop loss e take profit.

- Le quote nella direzione della posizione si coprono dalla soglia più vicina al prezzo, ciascuna fino alla quantità
  netta rimasta. L'ordine ha la quantità esplicita, è «solo riduzione» ed è legato al flusso: lo scatto è suo.
- Le quote contro la posizione, e le parti non coperte, si controllano ogni minuto con lo stop che segue il prezzo e
  si chiudono con un ordine della loro quantità.
- A ogni cambio delle quote dell'asset le protezioni si ricalcolano, mettendo le nuove prima di togliere le vecchie.
- Il simulato esegue le protezioni per quantità.

### Conseguenze

- A piattaforma ferma le quote contro la posizione non hanno stop: sono però coperte dalla direzione opposta.
- Prima di un conto vero va provato sulla testnet.

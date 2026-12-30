# ADR liquidazione-del-margine-in-comune-sul-simulato — Il simulato liquida insieme le posizioni in comune

- Stato: proposta (30 dicembre 2026)
- Requisiti: R6.3.6 (889); R6.3.2, R6.3.5
- Collegate: ADR margine-isolato-o-in-comune-scelto-per-conto, ADR exchange-simulato-con-porte-di-lettura-e-scrittura
- Verifica: scenari e prove unitarie

## Contesto e problema

Il simulato liquida ogni posizione al suo prezzo di liquidazione e le fa perdere al più il margine. Con il margine in
comune la garanzia è il saldo del conto.

## Fattori decisionali

- Regole di Hyperliquid per il margine «cross»: le posizioni in comune si liquidano quando il valore che le garantisce
  scende al loro margine di mantenimento (metà del margine alla leva massima dell'asset, come già nel simulato).
- Un conto simulato deve dare un risultato mai più favorevole di quello vero.

## Opzioni considerate

1. Liquidazione di tutte le posizioni in comune insieme, ai prezzi letti.
2. Liquidazione una posizione alla volta, la peggiore per prima, finché il conto torna sopra la soglia.

## Decisione

Opzione 1. Il valore che garantisce le posizioni in comune è il saldo più il loro PnL non realizzato, meno il margine
delle posizioni isolate e quello impegnato dagli ordini in attesa. Sotto la somma dei margini di mantenimento ai prezzi
letti si chiudono tutte, senza commissione; la perdita non porta il saldo sotto zero. Il modo di ogni posizione
simulata è persistito; quelle esistenti sono isolate. Stop e obiettivo si regolano prima, come oggi. Il margine usato
di una posizione resta quello di ingresso.

## Alternative scartate

- Una alla volta: più favorevole, e non è ciò che l'exchange garantisce.

## Conseguenze

Rispetto a Hyperliquid il margine usato non segue il prezzo corrente: la liquidità disponibile del simulato può
differire di poco.

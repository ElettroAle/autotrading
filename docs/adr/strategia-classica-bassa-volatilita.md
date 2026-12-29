# ADR strategia-classica-bassa-volatilita — Seconda strategia classica nel catalogo, con la classifica condivisa

- Stato: proposta (29 dicembre 2026)
- Requisiti: R7.2.7; R5.5.9, R7.1.1, R7.2.5

## Contesto

La forza relativa è l'unica strategia classica. Gli studi sui flussi chiedono una seconda regola poco correlata.

## Decisione

«Bassa volatilità» entra nel catalogo del domain di `flows`: classifica per volatilità giornaliera, long sui più calmi e
short sui più agitati. La classifica, le posizioni e le decisioni comuni alle due strategie stanno in
`ranking_strategy.py`; ogni strategia dichiara il valore che legge, il verso della classifica e le sue parole. Una
strategia dice ciò che legge come variazione di prezzo o volatilità giornaliera, e la selezione delle fonti ne ricava i
parametri. Le categorie registrate restano «forte» (in cima, long) e «debole» (in fondo, short).

## Alternative scartate

- Una seconda copia della classifica: duplicazione.
- Un parametro della forza relativa per classificare sulla volatilità: nome e parole direbbero il contrario di ciò che
  fa.

## Conseguenze

La dashboard mostra le categorie della classifica con le parole «forte» e «debole» anche per la bassa volatilità.

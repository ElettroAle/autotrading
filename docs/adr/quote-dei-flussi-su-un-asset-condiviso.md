# ADR quote-dei-flussi-su-un-asset-condiviso — Ogni flusso di un asset condiviso ha la sua quota, tenuta dalla piattaforma

- Stato: proposta (1 gennaio 2027)
- Requisiti: US 907 R1.1.10, Task 909
- Collegate: ADR 0044, 0063 (totali dei flussi), 0062
- Verifica: scenari e prove unitarie, integrazione su PostgreSQL

## Contesto e problema

L'exchange tiene una sola posizione per asset del conto. R1.1.10 chiede che più flussi abbiano ciascuno direzione,
quantità, ingresso, risultato, commissioni e funding propri sullo stesso asset.

## Fattori decisionali

- Chi non condivide non vede differenze (R1.1.10).
- Risultati veri (R1.6.1); nessuna duplicazione; regole nel domain.
- La riconciliazione del saldo deve continuare a confrontare i valori dell'exchange.

## Opzioni considerate

1. **Quote registrate dalla piattaforma solo per gli asset condivisi**; per gli altri resta la lettura dall'exchange.
2. Quote per ogni flusso e asset, sempre: un solo percorso, ma cambia tutto ciò che oggi funziona e va ricostruito
   per le posizioni esistenti.
3. Quote ricalcolate ogni volta dallo storico delle esecuzioni: senza stato nuovo, ma dipende da uno storico completo.

## Esito della decisione

Scelta: **opzione 1**.

- Un asset è condiviso quando lo hanno due o più flussi che tengono il conto (né bozze né archiviati).
- La quota (conto, flusso, asset) ha direzione, quantità, ingresso, leva e margine. Nasce quando l'asset diventa
  condiviso: la posizione aperta diventa la quota del flusso che l'aveva; gli altri partono da zero. Quando l'asset
  torna di un solo flusso, la sua posizione è di nuovo quella dell'exchange e la quota si rimuove.
- Un punto solo del domain dà le posizioni di un flusso: la quota per gli asset condivisi, la posizione dell'exchange
  per gli altri. Ogni lettore (stato, capitale, esposizione, rischio, equity, memoria) passa da lì.
- Il risultato realizzato di una quota si calcola sul suo ingresso; il margine e il non realizzato dal prezzo di
  mercato. Le esecuzioni registrate restano con i valori dell'exchange; i totali del flusso usano quelli della quota.
- Le commissioni sono del flusso che ha chiesto l'ordine. Il funding di un'ora si divide in proporzione alle quantità
  con segno: le parti sommano all'addebito dell'exchange.
- La somma delle quote con segno è la posizione dell'exchange.

### Conseguenze

- Una tabella nuova con row level security; flussi senza condivisione non la usano.

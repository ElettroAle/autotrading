# ADR comandi-liquidazione-e-riconciliazione-sulle-quote — Comandi, liquidazione e riconciliazione su un asset condiviso

- Stato: proposta (1 gennaio 2027)
- Requisiti: US 907 R1.1.10, Task 912
- Collegate: ADR quote-dei-flussi-su-un-asset-condiviso, 0064, 0075, chiusura-di-emergenza-per-ambito
- Verifica: scenari e prove unitarie

## Contesto e problema

Stop, emergenza, incasso, chiusura dal conto, liquidazione e riconciliazione presumono un solo flusso per asset.

## Fattori decisionali

- R1.1.10, regole «chiusure e liquidazione». Chi non condivide non vede differenze.

## Opzioni considerate

1. **I comandi di un flusso muovono la sua quota; gli eventi del conto chiudono tutte le quote.**
2. Vietare i comandi del conto sugli asset condivisi: contraddice il requisito.

## Esito della decisione

Scelta: **opzione 1**.

- Ferma, emergenza e incasso chiudono la quota del flusso; lo storico riceve la chiusura della quota.
- La chiusura dal conto chiude la posizione dell'exchange e tutte le quote allo stesso prezzo; se la posizione è
  nulla e le quote no, le chiude al prezzo di mercato. Una chiusura fatta fuori dalla piattaforma fa lo stesso.
- La liquidazione chiude tutte le quote al suo prezzo; il costo oltre quel prezzo va alle quote nella direzione della
  posizione, in proporzione.
- Se la posizione letta non è la somma delle quote, la riconciliazione registra l'allarme esistente e l'asset non
  accetta aperture finché non torna.
- La valutazione di una quota senza posizione sul conto usa il prezzo di mercato (ADR
  aperture-e-chiusure-di-un-flusso-sulla-sua-quota): il ripiego sull'ultimo prezzo eseguito presente nel codice si
  rimuove.
- Le esecuzioni parziali di una protezione entrano nello storico della quota, e registrare un evento di un flusso
  non cancella le protezioni degli altri.

# ADR aperture-e-chiusure-di-un-flusso-sulla-sua-quota — Gli ordini di un flusso su un asset condiviso muovono la sua quota

- Stato: proposta (1 gennaio 2027)
- Requisiti: US 907 R1.1.10, Task 910
- Collegate: ADR quote-dei-flussi-su-un-asset-condiviso, chiusura-parziale-in-percentuale, asset-del-flusso-dall-elenco (0147)
- Verifica: scenari e prove unitarie

## Contesto e problema

Oggi il conflitto sugli asset (R1.1.2) vieta la condivisione, le chiusure prendono tutta la posizione dell'exchange e
il controllo del rischio rifiuta un'apertura su una posizione aperta.

## Fattori decisionali

- R1.1.10 supera il divieto di R1.1.2: «non c'è niente da configurare».
- L'ordine mandato ha la quantità chiesta dal flusso.

## Opzioni considerate

1. **Stessi intenti di oggi applicati alla quota**: l'ordine è la quantità della quota, senza «solo riduzione».
2. Un ordine netto per tutti i flussi di un giro: meno commissioni, ma lega i cicli di flussi indipendenti (R1.2.1).

## Esito della decisione

Scelta: **opzione 1**.

- Il divieto di R1.1.2 si rimuove, in creazione, modifica, avvio e nell'universo automatico, che non esclude più gli
  asset degli altri flussi (supera questa parte di R7.2.4 e R2.4.1). La rimozione di un asset da un flusso è
  bloccata solo se il flusso ha una quota o una posizione su quell'asset.
- Il flusso è «con posizione aperta» se la sua quota lo è. Chiudere manda la quantità della quota; su un asset
  condiviso l'ordine non è «solo riduzione», perché può cambiare il segno della posizione del conto.
- La leva impostata è la più bassa tra i flussi dell'asset.
- Due flussi non mandano insieme ordini sullo stesso asset: un blocco per (conto, asset) nell'adapter di PostgreSQL.
- Si annullano solo gli ordini in attesa del flusso che chiude.
- Le quote di un asset condiviso si registrano, dalla posizione che c'è, prima del primo ordine di un altro flusso.
- Una quota si valuta al prezzo di mercato letto dall'exchange, anche quando le quote si annullano e il conto non ha
  posizione: mai all'ultimo prezzo eseguito.

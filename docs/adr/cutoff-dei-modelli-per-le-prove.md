# ADR cutoff-dei-modelli-per-le-prove — Data di cutoff dei modelli e prove «potenzialmente viziate»

- Stato: proposta (2 gennaio 2027)
- Requisiti: US 328 R4.2.5, Task 329
- Collegate: prove-dei-flussi-discrezionali

## Contesto e problema

Un modello può ricordare i prezzi di giorni su cui è stato addestrato. Il catalogo dei fornitori non sempre dichiara
la data di cutoff.

## Opzioni considerate

1. **Catalogo quando la dichiara, altrimenti indicata dall'utente per modello, altrimenti «sconosciuta»**.
2. Tabella di date scritta nel codice: invecchia e può essere sbagliata.
3. Nessun avviso: il risultato inganna.

## Esito della decisione

Scelta: **opzione 1**.

- La data del catalogo vince; quella dell'utente vale per i suoi flussi e prove, per modello, e si imposta dalla
  schermata della nuova prova (dashboard, API, MCP).
- Periodo che inizia prima del cutoff: «potenzialmente viziato» nella stima, nel risultato e nella classifica.
  Cutoff non noto: «cutoff del modello sconosciuto, risultato da prendere con cautela». Le strategie classiche non
  hanno avvisi.

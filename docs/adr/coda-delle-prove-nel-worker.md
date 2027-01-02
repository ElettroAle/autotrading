# ADR coda-delle-prove-nel-worker — Le prove si eseguono in coda nel worker

- Stato: proposta (2 gennaio 2027)
- Requisiti: US 317 R4.2.1, Task 318, 319
- Collegate: ADR 0021, 0042
- Verifica: scenari e prove unitarie, integrazione su PostgreSQL

## Contesto e problema

Una prova dura da secondi a molti minuti e non deve togliere spazio ai cicli veri.

## Opzioni considerate

1. **Coda nella tabella delle prove, servita da un filo in background del worker.**
2. Chiamata sincrona attraverso l'API interna: scade e si perde a ogni rilascio.
3. Un contenitore a sé: una macchina in più da dimensionare per un solo utente.

## Esito della decisione

Scelta: **opzione 1**. Il worker esegue una prova alla volta per utente, in ordine di richiesta, con un solo filo: i
cicli veri restano sui loro. Aggiorna l'avanzamento e controlla l'annullamento tra un ciclo e l'altro; i cicli già
simulati restano. Al riavvio una prova in esecuzione torna in coda e ricomincia da capo. La stima (numero di cicli) si
calcola senza avviare nulla; la richiesta parte solo con la conferma. API e strumenti MCP usano gli stessi casi d'uso.

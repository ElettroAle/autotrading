# ADR prove-dei-flussi-discrezionali — Le prove dei flussi che decidono con un modello IA

- Stato: proposta (2 gennaio 2027)
- Requisiti: US 317 R4.2.1, US 321 R4.2.2, US 669 R7.3.1, Task 319, 322, 323
- Collegate: la-prova-esegue-il-grafo-del-ciclo-con-porte-simulate, coda-delle-prove-nel-worker, 0007

## Contesto e problema

Finora la prova rifiuta i flussi discrezionali. Per provarli serve chiamare il modello a ogni ciclo simulato, con dati
che esistevano in quell'istante, e ogni chiamata costa denaro vero dell'utente.

## Opzioni considerate

1. **Stesso motore delle prove, col passo dell'agente vero**: il modello si chiama dal worker con la chiave
   dell'utente, i dati vengono dalle letture registrate e dagli storici.
2. Risposte del modello riusate dai cicli veri: copre solo gli istanti già eseguiti e non prova modifiche.
3. Modello sostituito da una regola: non prova il flusso.

## Esito della decisione

Scelta: **opzione 1**.

- La stima dice cicli, chiamate al modello e costo, e su che cosa si basa il costo: la media delle ultime chiamate
  del flusso, se ci sono, altrimenti i prezzi del catalogo per una dimensione tipica della richiesta. La prova parte
  solo con la conferma. Senza chiave del fornitore è rifiutata con il motivo.
- Dati di ogni istante: prima le letture delle fonti registrate dai cicli veri per quell'istante; dove mancano, lo
  storico degli adapter che lo offrono (candele dell'exchange, da cui indicatori, pivot e previsione; indice storico
  di alternative.me). Le altre fonti sono assenti con il motivo «storico non disponibile». Nessun dato successivo
  all'istante simulato.
- Memoria e note del modello vivono solo nella prova, vuote all'inizio; il flusso vero non cambia. Il costo vero di
  ogni chiamata è nei cicli della prova e nel totale del risultato.
- Una chiamata fallita registra il ciclo fallito e la prova continua; un errore permanente (chiave rifiutata, credito
  finito) ferma la prova con il motivo.
- Dashboard e MCP: la nuova prova accetta i flussi discrezionali, mostra il costo stimato e lo fa confermare; le
  modifiche valide per la prova sono modello, istruzioni e asset.

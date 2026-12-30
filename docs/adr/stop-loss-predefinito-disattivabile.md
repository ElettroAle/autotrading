# ADR stop-loss-predefinito-disattivabile — Lo stop loss predefinito di un flusso si può spegnere

- Stato: proposta (29 dicembre 2026)
- Requisiti: R5.5.10; R3.1.2, R3.1.3, R5.5.1, R7.2.5
- Supera: la parte dell'ADR stop-loss-e-take-profit-predefiniti-del-flusso che rende obbligatorio lo stop loss
  predefinito, e la parte dell'ADR ordini-di-protezione-sull-exchange per cui nessuna posizione di un flusso resta
  senza stop

## Contesto

Ogni apertura di un flusso riceve uno stop loss. Le strategie che chiudono e invertono da sé vengono chiuse prima dallo
stop, e gli studi sui flussi chiedono di poterlo spegnere.

## Decisione

Il valore 0 dello stop loss predefinito significa nessuno stop predefinito; non indicato resta 5. Con 0 vale solo lo
stop dell'agente, senza limite di distanza, e una posizione senza stop non ne riceve uno. Gli stop già sull'exchange
restano. Lo stesso vale per il parametro «stop loss» della strategia «Forza relativa».

## Alternative scartate

- Un interruttore separato: due campi per la stessa impostazione, e una migrazione.
- Assente uguale a spento: cambierebbe i flussi creati senza indicarlo, che oggi ricevono 5.

## Conseguenze

Una posizione senza stop può perdere tutto il suo margine e, a leva maggiore di 1, essere liquidata dall'exchange.

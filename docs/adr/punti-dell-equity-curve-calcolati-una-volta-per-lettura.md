# ADR punti-dell-equity-curve-calcolati-una-volta-per-lettura — I punti dell'equity curve si calcolano una volta per lettura

- Stato: proposta (2 gennaio 2027)
- Requisiti: R2.2.8 (897), Bug 917, Task 918
- Collegate: ADR 0137, ADR curva-dell-equity-dettagliata-con-i-cicli-marcati
- Verifica: prova

## Contesto e problema

La variazione percentuale di ogni punto è riferita al primo punto della curva. `FlowEquity` ricalcola l'intera curva (unione, riduzione e ordinamento di cicli e letture) a ogni accesso ai punti, e la variazione di ogni punto vi accede: una risposta con 1000 punti ricalcola la curva oltre 1000 volte e il tempo cresce con la storia del flusso.

## Fattori decisionali

- CLAUDE.md: la logica sta nel domain, usata allo stesso modo da API, MCP e prove; nessuna duplicazione.
- ADR curva-dell-equity-dettagliata-con-i-cicli-marcati: la riduzione dei punti è un calcolo puro del domain.

## Decisione

`FlowEquity` calcola i punti una sola volta alla costruzione e li conserva; i punti e la variazione percentuale leggono quel valore. Punti, ordine e numeri restano identici.

## Alternative scartate

- Passare il primo punto a ogni chiamata dagli adapter in ingresso: la correzione andrebbe ripetuta in API, MCP e prove.
- Cache del risultato fra le richieste: invalidazione in più per un calcolo che, fatto una volta, costa decine di millisecondi.

## Conseguenze

- Il costo della risposta torna lineare nel numero di letture. Le letture del periodo si caricano ancora tutte: ridurle in PostgreSQL è un lavoro a parte, se servirà.

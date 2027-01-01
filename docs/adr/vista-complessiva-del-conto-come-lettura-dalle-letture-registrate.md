# ADR vista-complessiva-del-conto-come-lettura-dalle-letture-registrate — Il totale del conto è la somma dei suoi flussi

- Stato: proposta (1 gennaio 2027)
- Requisiti: US 908 R2.2.9, Task 914
- Collegate: ADR quote-dei-flussi-su-un-asset-condiviso, 0116
- Verifica: scenari e prove unitarie

## Contesto e problema

R2.2.9 chiede valore, guadagno, andamento nel tempo, flussi e posizioni per asset di un conto, da dashboard, API e MCP.

## Fattori decisionali

- Nessuna duplicazione: lo stato dei flussi, le quote, i valori registrati e il periodo esistono già.
- ADR 0116: la dashboard non calcola ciò che l'API non espone. La MCP ha gli stessi casi d'uso.

## Opzioni considerate

1. **Un caso d'uso di lettura** che somma le letture dei flussi del conto.
2. La dashboard compone le letture esistenti: la MCP dovrebbe rifarlo e il calcolo starebbe in due posti.
3. Una serie del conto registrata a parte: nuovo stato, vuota per il passato.

## Esito della decisione

Scelta: **opzione 1**: un caso d'uso in `application/flows`, con un percorso API e uno strumento MCP.

- Flussi del conto né in bozza né archiviati. Totale = somma dei valori e dei guadagni dei flussi nel periodo; la
  percentuale è sul capitale dei flussi. Il saldo libero del conto non vi entra.
- La serie del totale somma, a ogni istante registrato, l'ultimo valore noto di ogni flusso.
- Le posizioni si raggruppano per asset, con l'esposizione al rialzo e al ribasso e la somma con segno.

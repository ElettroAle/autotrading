# ADR quote-leggibili-da-dashboard-api-e-mcp — Le quote si leggono dalle letture esistenti

- Stato: proposta (1 gennaio 2027)
- Requisiti: US 907 R1.1.10, Task 913
- Collegate: ADR quote-dei-flussi-su-un-asset-condiviso, 0116
- Verifica: scenari e prove unitarie, prove della dashboard

## Contesto e problema

Flusso e conto devono mostrare la quota e la posizione complessiva, in dashboard, API e MCP.

## Opzioni considerate

1. **Arricchire le letture esistenti** di stato del flusso e del conto.
2. Nuovi percorsi dedicati alle quote: due letture da comporre per la stessa domanda.

## Esito della decisione

Scelta: **opzione 1**: lo stato del flusso riporta la sua quota con «condiviso» vero; lo stato del conto riporta la
posizione complessiva e le quote per flusso. Senza asset condivisi le risposte hanno i valori di oggi.

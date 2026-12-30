# ADR seleziona-tutti-nella-classifica — Seleziona e deseleziona tutti nella classifica

- Stato: proposta (29 dicembre 2026)
- Requisiti: R2.4.4 (892), Task 894
- Collegate: ADR confronto-senza-limite-di-flussi, ADR 0136
- Verifica: prova

## Contesto e problema

Con un numero illimitato di flussi, sceglierli uno a uno è lento.

## Fattori decisionali

- Richiesta del proprietario del 29 dicembre 2026 e criteri di accettazione del requisito.
- CLAUDE.md: regola delle dipendenze e delle porte, parte MCP di ogni lettura dei dati dell'utente, nessuna logica di business nella dashboard.

## Opzioni considerate

1. Due comandi nella classifica, sui flussi che la classifica mostra nel periodo scelto.
2. Una casella a tre stati nell'intestazione della tabella: su telefono la classifica non ha sempre un'intestazione.

## Esito della decisione

Opzione 1. «Seleziona tutti» sceglie tutti i flussi mostrati in classifica; «Deseleziona tutti» svuota la scelta. La scelta resta nella query string (ADR 0136).

### Conseguenze

- Nessuna nuova chiamata all'API.

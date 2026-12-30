# ADR grafico-prima-degli-asset-nella-panoramica — Nella panoramica l'equity curve segue il riepilogo

- Stato: proposta (29 dicembre 2026)
- Requisiti: R6.5.7 (895), Task 896
- Sostituisce: nell'ADR riquadro-dell-ultima-decisione-nella-panoramica, la posizione del riquadro subito sotto il riepilogo
- Collegate: ADR pagina-del-flusso-a-schede-sotto-un-periodo-comune
- Verifica: prova

## Contesto e problema

Nella panoramica il grafico viene dopo classifica della strategia, lista delle monete e ultima decisione, che su telefono occupano più schermate.

## Fattori decisionali

- Richiesta del proprietario del 29 dicembre 2026 e criteri di accettazione del requisito.
- CLAUDE.md: regola delle dipendenze e delle porte, parte MCP di ogni lettura dei dati dell'utente, nessuna logica di business nella dashboard.

## Opzioni considerate

1. Spostare l'equity curve (con la sua legenda) subito dopo il riepilogo.
2. Spostare in fondo le sezioni degli asset: allontana anche l'ultima decisione dalle posizioni senza motivo.

## Esito della decisione

Opzione 1. Ordine: riepilogo (o prontezza della bozza), equity curve, poi le altre sezioni nell'ordine di oggi. Solo la dashboard.

### Conseguenze

- Nessun dato nuovo e nessuna chiamata in più.

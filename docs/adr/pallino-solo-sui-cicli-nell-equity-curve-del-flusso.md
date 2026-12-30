# ADR pallino-solo-sui-cicli-nell-equity-curve-del-flusso — Nel grafico del flusso il pallino è solo sui cicli

- Stato: proposta (29 dicembre 2026)
- Requisiti: R2.2.8 (897), Task 900
- Collegate: ADR 0121, ADR curva-dell-equity-dettagliata-con-i-cicli-marcati, ADR cicli-falliti-sull-equity-curve
- Verifica: prova

## Contesto e problema

Il grafico disegna un pallino su ogni punto; con i punti intermedi i cicli non si distinguerebbero più.

## Fattori decisionali

- Richiesta del proprietario del 29 dicembre 2026 e criteri di accettazione del requisito.
- CLAUDE.md: regola delle dipendenze e delle porte, parte MCP di ogni lettura dei dati dell'utente, nessuna logica di business nella dashboard.

## Opzioni considerate

1. La dashboard chiede la curva dettagliata e disegna il pallino solo sui punti di ciclo.
2. Pallini diversi per i punti intermedi: con centinaia di punti il grafico si riempie.

## Esito della decisione

Opzione 1. Il grafico del flusso usa la curva dettagliata, con la linea continua su tutti i punti, l'asse del tempo proporzionale agli istanti e il pallino solo sui cicli; i segni dei cicli falliti e la selezione di un intervallo restano. Se il periodo ha un solo punto e non è di un ciclo, il punto si disegna comunque: senza, il grafico sarebbe vuoto. Il confronto fra flussi non cambia.

### Conseguenze

- Al più 1000 punti disegnati.

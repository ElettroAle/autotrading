# ADR confronto-senza-limite-di-flussi — Il confronto accetta qualsiasi numero di flussi

- Stato: proposta (29 dicembre 2026)
- Requisiti: R2.4.4 (892), Task 893
- Sostituisce: nell'ADR 0137, «Fino a 5 curve» e «al più 5»; negli ADR 0136 e 0121, il limite di cinque flussi scelti
- Verifica: prova

## Contesto e problema

Il confronto si ferma a cinque flussi e il sesto è scartato in silenzio. Il proprietario chiede un numero illimitato (29 dicembre 2026).

## Fattori decisionali

- Richiesta del proprietario del 29 dicembre 2026 e criteri di accettazione del requisito.
- CLAUDE.md: regola delle dipendenze e delle porte, parte MCP di ogni lettura dei dati dell'utente, nessuna logica di business nella dashboard.

## Opzioni considerate

1. Togliere il limite e distinguere le curve con colore e tratto, mantenendo una lettura per flusso.
2. Alzare il limite (10 o 20): non è ciò che è chiesto.
3. Aggiungere un endpoint per più flussi: ADR 0137 lo ha scartato e nessun requisito di prestazioni lo chiede.

## Esito della decisione

Opzione 1. La selezione, l'indirizzo della pagina e il grafico non hanno un numero massimo. Le prime cinque curve usano la tavolozza accessibile di oggi; le successive ripetono i colori con tratti diversi e, finiti anche i tratti, generano altri colori. La legenda e il tooltip nominano ogni curva e restano leggibili su telefono con molte curve (il tooltip non esce dallo schermo). Resta una lettura di equity per flusso, sui soli cicli. Lo scenario di R2.4.3 «Al massimo cinque flussi» è superato e il file si aggiorna.

### Conseguenze

- Con molti flussi partono altrettante richieste all'API, che leggono solo il database.

# ADR la-prova-esegue-il-grafo-del-ciclo-con-porte-simulate — Stesso grafo, porte della prova

- Stato: proposta (2 gennaio 2027)
- Requisiti: US 317 R4.2.1, US 324 R4.2.3, Task 318, Task 325
- Collegate: ADR 0104, ADR exchange-simulato-con-porte-di-lettura-e-scrittura, docs/architecture.md §11
- Verifica: scenari e prove unitarie

## Contesto e problema

La prova deve decidere come il flusso vero, senza toccare conto, notifiche e registri.

## Fattori decisionali

- docs/architecture.md §11 e il Task 318: stesso grafo, orologio simulato ed exchange simulato iniettati.
- Nessun comportamento che si allontani dal ciclo vero: strategia e controlli di rischio sono gli stessi.

## Opzioni considerate

1. **`CycleGraph` con porte della prova** in memoria.
2. Un secondo motore che richiama solo strategia e simulatore: più corto, ma si allontana dal ciclo vero.

## Esito della decisione

Scelta: **opzione 1**. La prova pilota `CycleGraph` (non `RunCycleUseCase`, che porta lock, pause e avvisi del flusso
vero) con orologio simulato, checkpoint in memoria e passi della prova sopra lo stato simulato in memoria: conto,
posizioni e funding con il motore puro di `domain/orders/simulation`, strategia e `RiskCheck` di dominio. La
riconciliazione non esiste in una prova. Il contesto `flows` dichiara nelle sue porte ciò che gli serve (nessun ponte
tra contesti, nessuna logica di business negli adapter). Avvisi, pause automatiche e campioni delle fonti non si
scrivono; le regole di perdita massima del flusso sospendono le aperture della prova come dal vivo.

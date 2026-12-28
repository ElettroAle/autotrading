# ADR primo-avvio-dei-controlli-senza-leggere-l-ora — Primo avvio dei controlli senza leggere l'ora nell'adapter

- Stato: proposta (28 dicembre 2026)
- Requisiti: Bug 870
- Collegate: `.claude/rules/tech-system-clock.md`, `.claude/rules/tech-apscheduler.md`, ADR 0112
- Verifica: prova

## Contesto e problema

`adapters/outbound/apscheduler/check_scheduler.py:49` passa `next_run_time=datetime.now(UTC)` per far partire subito
il primo controllo. La rule `tech-system-clock.md` dice che nessun modulo fuori da `system_clock` chiama
`datetime.now`; nessun test di architettura lo verifica, e la violazione è passata.

## Fattori decisionali

- Un adapter non riceve porte (CLAUDE.md): l'adapter APScheduler non può chiedere l'ora alla porta dell'orologio.
- APScheduler esegue subito un job aggiunto senza trigger: l'istante lo calcola la libreria, non il nostro codice.

## Opzioni considerate

### 1. Il primo controllo come job senza trigger, il periodico senza `next_run_time`

- Pro: nessuna ora letta dal nostro codice; il comportamento resta: un controllo subito, poi ogni intervallo.

### 2. L'istante del primo avvio come parametro di `keep`

- Contro: il chiamante dovrebbe leggere l'orologio solo per questo; più codice per lo stesso effetto.

## Esito della decisione

Scelta: **opzione 1**. In più, una regola dei test di architettura: nessun modulo di `src/` fuori da
`adapters/outbound/system_clock/` chiama `datetime.now`, `datetime.utcnow`, `date.today` o `time.time`, con un esempio
che la viola e uno conforme.

## Conseguenze

- Il primo controllo parte subito come oggi; nessun cambio di comportamento.

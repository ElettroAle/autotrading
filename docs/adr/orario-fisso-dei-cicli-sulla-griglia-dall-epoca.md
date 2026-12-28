# ADR orario-fisso-dei-cicli-sulla-griglia-dall-epoca — Cicli a orario fisso su una griglia dall'epoca, calcolata dalla pianificazione

- Stato: proposta (26 dicembre 2026)
- Requisiti: US 833 R1.1.9, Task 861; R1.2.1, R1.1.3, R1.2.4
- Sostituisce: ADR 0041 nella pianificazione da `anchor + k·interval`, quando il flusso ha un orario di partenza
- Collegate: ADR 0094 (ciclo in `flows`), ADR 0104 (grafo del ciclo); `.claude/rules/context-flows.md`,
  `.claude/rules/tech-apscheduler.md`, `.claude/rules/tech-dashboard.md`, `.claude/rules/tech-mcp.md`
- Verifica: prova

## Contesto e problema

`CycleSchedule` pianifica il primo ciclo all'avvio o alla ripresa del flusso (`anchor`) e poi uno ogni intervallo
(R1.2.1). R1.1.9 chiede un orario di partenza facoltativo, in ore e minuti UTC: impostato, i cicli partono all'orario e
ai suoi multipli dell'intervallo, così le decisioni usano candele chiuse e sono confrontabili tra i giorni.

## Fattori decisionali

- R1.1.9 (proprietario): campo facoltativo «Orario di partenza» accanto all'intervallo; vuoto, come oggi; ammesso solo
  con un intervallo che divide 24 ore o ne è un multiplo, giorni contati dal 1 gennaio 1970; primo ciclo all'istante
  successivo dell'orario all'avvio e alla ripresa; un ciclo su richiesta non sposta gli orari; un ciclo saltato si
  recupera come oggi; la modifica è una versione nuova della configurazione (R1.1.3) e vale dal ciclo successivo;
  Panoramica con il prossimo ciclo in ora locale e l'UTC fra parentesi; strumenti MCP di creazione, modifica e lettura.
- `CLAUDE.md`: regole di business nel domain, in un solo punto.
- `CycleSchedule` si costruisce in due punti: `Flow.planned_schedule` e la lettura della pianificazione in
  `adapters/outbound/sqlalchemy/scheduling.py`.

## Opzioni considerate

### 1. Griglia dall'epoca nella pianificazione, ancora invariata

Gli istanti sono `1970-01-01T00:00Z + orario + k × intervallo`; il primo ciclo è il primo istante della griglia non
prima dell'ancora.

- Pro: una formula sola per gli intervalli che dividono 24 ore e per i multipli di 24 ore (i giorni dall'epoca).
- Pro: l'ancora resta l'istante di avvio o ripresa: nessun dato nuovo da migrare, e una modifica dell'orario vale dal
  ciclo successivo perché la pianificazione la legge dalla configurazione in vigore.
- Contro: la pianificazione riceve anche l'orario.

### 2. Ancora spostata all'orario all'avvio

- Contro: una modifica dell'orario a flusso attivo richiederebbe di riscrivere l'ancora; due regole invece di una.

## Esito della decisione

Scelta: **opzione 1**.

### Conseguenze

- **Domain.** Value object dell'orario di partenza (ore e minuti UTC) nella configurazione del flusso, facoltativo.
  La configurazione rifiuta un orario con un intervallo che non divide 24 ore né ne è un multiplo, con il motivo «con un
  orario di partenza l'intervallo divide 24 ore o ne è un multiplo» (errore tipizzato, 400). `CycleSchedule` riceve
  l'orario facoltativo: senza, invariata; con, l'istante di partenza è il primo della griglia non prima dell'ancora, e
  `due_at`, `next_after` e il recupero dei cicli saltati lavorano su quella partenza.
- Un ciclo eseguito subito su richiesta non tocca ancora né griglia.
- **Persistenza.** L'orario sta nel JSON della configurazione versionata, come l'intervallo: nessuna colonna nuova; la
  lettura della pianificazione lo passa a `CycleSchedule`. Una configurazione senza il campo vale «nessun orario».
- **API e MCP.** Creazione, modifica, lettura e confronto delle versioni della configurazione portano l'orario
  (`"HH:MM"` UTC o assente); gli strumenti MCP di creazione, modifica e lettura lo accettano con la stessa regola;
  importazione ed esportazione della strategia lo conservano.
- **Dashboard.** Nel modulo del flusso, accanto all'intervallo, il campo «Orario di partenza» (ore e minuti UTC) con
  pulsante info ed errore sotto il campo; la Panoramica mostra il prossimo ciclo in ora locale con l'UTC fra parentesi.
- **Specifiche.** `.feature` R1.1.9 in `specs/E1-flussi-autonomi/F1.1-flussi-di-trading/R1.1.9-orario-fisso-dei-cicli/`:
  pianificazione in `worker`, rifiuto del salvataggio in `api`, Panoramica in `dashboard`, strumenti in `mcp`.

## Ulteriori informazioni

- US 833 R1.1.9.

# ADR chiusura-parziale-in-percentuale — Chiusura parziale di una posizione in percentuale, dall'agente e dal comando manuale

- Stato: proposta (26 dicembre 2026)
- Requisiti: US 365 R5.4.1, Task 366; R1.4.4, R1.5.4, R0.3.2, R3.1.2
- Sostituisce: ADR 0023 nella chiusura sempre per l'intera dimensione; ADR 0061 nella regola che porta nello storico
  ogni chiusura manuale; ADR ordini-di-protezione-sull-exchange nella cancellazione delle protezioni dopo ogni chiusura;
  il fattore «un flusso apre e chiude una posizione per intero» di ADR
  apertura-del-flusso-come-somma-degli-ordini-dello-stesso-ciclo e la conseguenza omonima di ADR
  riparazione-delle-chiusure-doppie-fuori-dalla-piattaforma
- Collegate: ADR 0023 e 0024 (chiusura nel worker), ADR 0063 (registro dalla riconciliazione del conto), ADR 0070 (PnL
  della chiusura dall'exchange), ADR ordini-di-protezione-sull-exchange, ADR inversione-in-due-passi-nel-ciclo, ADR
  aperture-controllate-dopo-le-chiusure-del-ciclo; `.claude/rules/context-flows.md`, `.claude/rules/context-orders.md`,
  `.claude/rules/context-agent.md`
- Verifica: prova

## Contesto e problema

Oggi una chiusura è sempre totale (`CloseIntent`, R1.4.4) e così il comando manuale (`ClosePositionUseCase`, R0.3.2).
R5.4.1 chiede di chiudere una percentuale della posizione, da 1 a 100, per incassare parte del guadagno e lasciar
correre il resto. Stop loss e take profit stanno sull'exchange come ordini `positionTpsl` legati all'intera posizione
(ADR ordini-di-protezione-sull-exchange): una posizione ridotta li conserva, sulla quantità che resta.

## Fattori decisionali

- R5.4.1 (proprietario): percentuale da 1 a 100, 100 o nessuna è la chiusura totale; fuori intervallo la decisione è non
  conforme con «percentuale di chiusura da 1 a 100»; parte chiusa sotto il minimo dell'exchange non si esegue; residuo
  sotto il minimo chiude tutto, con il motivo nel ciclo; PnL della parte chiusa realizzato; la posizione restante
  conserva prezzo di apertura, stop e obiettivo con quantità ridotta; anche il comando manuale accetta la percentuale.
- `CLAUDE.md`: regole di business nel domain, in un solo punto; adapter senza decisioni; nessuna duplicazione.
- R1.5.4: un ordine sotto il minimo dell'exchange non si invia.
- La dashboard non ha oggi un comando di chiusura: il comando manuale è quello dell'API e dello strumento MCP.
- Decisione del proprietario, 26 dicembre 2026: opzione per flusso «Chiusura parziale», spenta per impostazione
  predefinita e per i flussi esistenti, perché un agente non la usi male prima che uno studio ne misuri il rendimento.
- Precedente dell'opzione «porta al minimo» (R1.5.4): campo booleano della configurazione versionata, modulo del flusso,
  API e strumenti MCP.

## Opzioni considerate

### 1. Percentuale come frazione della chiusura, decisa nel domain e portata fino all'ordine reduce-only

- Pro: una sola regola (intervallo, minimo, residuo) nel domain di `flows` per l'agente e nel domain di `orders` per la
  quantità dell'ordine; l'exchange tiene stop e obiettivo sulla quantità che resta senza ordini nuovi.
- Contro: il controllo del rischio di una chiusura parziale deve leggere quantità e prezzo della posizione e il minimo
  dell'exchange, che oggi una chiusura non legge.

### 2. Chiusura parziale come apertura opposta della quantità

- Contro: non è reduce-only, rischia di invertire la posizione e confonde storico e protezioni.

## Esito della decisione

Scelta: **opzione 1**.

### Conseguenze

- **Opzione del flusso.** La configurazione del flusso ha l'opzione booleana «Chiusura parziale» (`partial_close`),
  spenta per impostazione predefinita; una configurazione salvata senza il campo vale spenta, quindi nessuna migrazione e
  nessun flusso esistente cambia comportamento. Come «porta al minimo»: modulo del flusso nella dashboard con pulsante
  info, API, strumenti MCP di creazione, modifica e lettura, confronto delle versioni, importazione ed esportazione della
  strategia. Cambiarla è una versione nuova della configurazione (R1.1.3).
- **Agent, con l'opzione spenta.** Il formato delle decisioni e il system prompt predefinito non offrono la percentuale;
  una decisione «chiudi» con una percentuale diversa da 100 è non conforme con il motivo «chiusura parziale non attiva
  nel flusso» e non si esegue. L'opzione riguarda solo le decisioni dell'agente: il comando manuale accetta sempre la
  percentuale.
- **Agent, con l'opzione accesa.** La decisione «chiudi» accetta il campo facoltativo `percentuale` (intero da 1 a 100). Fuori intervallo la
  decisione è non conforme con il motivo «percentuale di chiusura da 1 a 100», come le altre regole di conformità della
  risposta. Il formato rigido delle decisioni e il system prompt predefinito la descrivono.
- **Flows, domain.** `CloseIntent` porta la percentuale; nessuna percentuale vale 100. `RiskCheck` controlla una
  chiusura parziale con quantità e prezzo della posizione e il minimo dell'exchange: se il valore della parte chiusa è
  sotto il minimo la decisione è bloccata con il motivo di R1.5.4; se il valore del residuo è sotto il minimo la
  chiusura diventa totale con la correzione «residuo sotto il minimo dell'exchange: chiusa tutta», che il registro del
  ciclo riporta. Una chiusura totale non legge i limiti dell'exchange, come oggi. Lo stato del rischio riceve quantità e
  prezzo di ogni posizione aperta.
- Una chiusura parziale non libera tutta la posizione: la posizione resta aperta, quindi nello stesso ciclo l'asset non
  prende un'apertura. Le aperture rinviate dopo le chiusure (ADR aperture-controllate-dopo-le-chiusure-del-ciclo) la
  trattano come ogni chiusura approvata.
- **Orders.** L'ordine di chiusura reduce-only si costruisce dalla posizione con la frazione richiesta (`HeldPosition`),
  arrotondata ai passi dell'exchange come ogni ordine; la richiesta di chiusura al worker porta la percentuale. Dopo una
  chiusura parziale eseguita le protezioni non si cancellano: restano legate alla posizione ridotta. Dopo una chiusura
  totale si cancellano come oggi.
- **Comando manuale.** `ClosePositionCommand`, l'endpoint di chiusura dell'API e lo strumento MCP `close_position`
  accettano la percentuale facoltativa, con la stessa regola dell'intervallo e del minimo (errori tipizzati, 400).
- **Chiusura che diventa totale.** Chi chiude sa se la posizione è chiusa tutta: la risposta della chiusura (worker,
  API, strumento MCP) dice se la posizione è chiusa tutta, anche quando lo diventa per la regola del residuo. Una
  chiusura manuale che chiude tutta la posizione entra nello storico delle posizioni chiuse, toglie il piano di uscita e
  manda la notifica come oggi; una che lascia la posizione aperta no.
- **PnL e storico.** Il PnL realizzato della parte chiusa arriva dall'esecuzione dell'exchange (ADR 0070) e la
  riconciliazione del conto lo attribuisce al flusso come ogni esecuzione (ADR 0063). La posizione restante mantiene il
  prezzo di apertura dell'exchange.
- **Specifiche.** `.feature` R5.4.1 in `specs/E5-evoluzioni/F5.4-evoluzioni-operative/R5.4.1-chiusura-parziale/`:
  scenari dell'agente in `worker`, chiusura manuale e opzione predefinita in `api`, opzione nel modulo in `dashboard`.

## Ulteriori informazioni

- RF-17.08 di `docs/requirements.md`.

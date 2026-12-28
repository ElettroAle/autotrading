# ADR risposta-contesto-e-costo-dell-agente-con-chiusura-in-percentuale — Risposta, contesto e costo dell'agente come regole del domain, con la chiusura in percentuale

- Stato: proposta (28 dicembre 2026)
- Requisiti: R1.4.3, R1.4.4, R1.4.5, R1.4.6; R5.4.1 (US 365, Task 366)
- Sostituisce: ADR 0038, superata per intero. Questa ADR ne riprende le decisioni; cambia solo la regola della
  chiusura, che non è più sempre totale.
- Collegate: ADR chiusura-parziale-in-percentuale, ADR system-prompt-del-flusso-come-modello-con-segnaposti, ADR
  risposta-del-modello-con-schema-rigido, ADR piano-di-uscita-nella-decisione-dell-agente, ADR
  inversione-in-due-passi-nel-ciclo, ADR prezzo-di-mercato-dichiarato-dall-exchange, ADR 0069;
  `.claude/rules/context-agent.md`

## Contesto e problema

A ogni ciclo l'agente riceve un contesto (R1.4.3) e risponde con una decisione per asset (R1.4.4). Una decisione non
conforme si scarta con il motivo; una risposta non leggibile scarta tutto (R1.4.5). Ogni chiamata registra token e
costo (R1.4.6). I motivi di scarto nominano i campi in italiano, per esempio «campo obbligatorio mancante: direzione».

L'ADR 0038 fissava queste regole nel domain di `agent` e stabiliva che «la chiusura è sempre totale». Con R5.4.1 il
proprietario ha deciso, il 26 dicembre 2026, che un flusso con l'opzione «Chiusura parziale» accesa può chiudere una
percentuale della posizione (ADR chiusura-parziale-in-percentuale). La decisione dell'ADR 0038 sulla chiusura non vale
più, quindi l'ADR 0038 si sostituisce per intero con questa.

## Fattori decisionali

- R5.4.1 (proprietario): percentuale da 1 a 100; 100, o nessuna percentuale, è la chiusura totale; fuori intervallo la
  decisione è non conforme con «percentuale di chiusura da 1 a 100».
- Decisione del proprietario, 26 dicembre 2026: opzione per flusso «Chiusura parziale», spenta per impostazione
  predefinita e per i flussi esistenti.
- `CLAUDE.md`: un'ADR accettata non si riscrive, la si sostituisce con una nuova che la dichiara superata.

## Esito della decisione

- **Formato della risposta**: un oggetto JSON `{"decisioni": [...]}`, una voce per asset con `asset`, `azione`,
  `direzione` (`long`, `short`), `quota` (frazione del capitale da 0 a 1, estremi inclusi), `leva` (intero da 1) e
  `ragionamento`. Le chiavi sono quelle dei motivi di scarto: il motivo nomina il campo come il modello l'ha ricevuto.
  Le azioni e i campi aggiunti dopo l'ADR 0038 restano quelli delle loro ADR: piano di uscita (ADR
  piano-di-uscita-nella-decisione-dell-agente), `aggiorna` (ADR
  aggiornamento-del-piano-di-uscita-di-una-posizione-aperta), `confidenza` (ADR confidenza-nella-decisione-e-confidenza-minima), `motivo` (ADR
  memoria-del-flusso-con-motivo-lunghezza-e-scelta-delle-decisioni) e `inverti` (ADR inversione-in-due-passi-nel-ciclo).
- **Chiusura**:
  - con l'opzione «Chiusura parziale» spenta, la chiusura è totale. Una percentuale diversa da 100 è non conforme con
    «chiusura parziale non attiva nel flusso»;
  - con l'opzione accesa, `chiudi` accetta il campo facoltativo `percentuale`, intero da 1 a 100. Nessuna percentuale
    vale 100. Fuori intervallo la decisione è non conforme con «percentuale di chiusura da 1 a 100».
- **Lettura** in `AgentResponse.read(testo, asset del flusso)` nel domain di `agent`:
  - controlli nell'ordine asset, azione, ragionamento, confidenza e motivo, poi per `apri` direzione, quota, leva e
    piano di uscita, per `aggiorna` il cambio del piano, per `inverti` quota, leva e piano di uscita, e per `chiudi` la
    percentuale; il primo che fallisce dà il motivo;
  - gli altri campi operativi di `chiudi` e `mantieni` si ignorano;
  - l'asset si legge in maiuscolo. Due decisioni sullo stesso asset sono ambigue e si scartano entrambe («decisione
    ripetuta per l'asset: BTC»);
  - un asset senza decisione è mancante e vale mantieni; un asset con la decisione scartata non è mancante;
  - una risposta che non è JSON, o non ha l'elenco `decisioni`, è non leggibile: ogni asset del flusso ha una decisione
    scartata con «risposta non leggibile» e il testo integrale resta registrato;
  - un blocco di codice Markdown attorno al JSON si toglie: è un'abitudine dei modelli, non un altro formato;
  - i numeri si leggono come `Decimal`; un booleano non vale come numero;
  - la leva oltre il massimo del flusso non è un caso di non conformità: è il controllo del rischio (R1.5.2).
- **Contesto** in `AgentContext.messages()`:
  - il messaggio di sistema è il system prompt del flusso (ADR system-prompt-del-flusso-come-modello-con-segnaposti).
    Le regole operative del predefinito dicono «chiusura totale» con l'opzione spenta e descrivono la percentuale con
    l'opzione accesa;
  - il messaggio utente è un documento JSON con l'ora corrente, il tempo dall'avvio detto a parole, lo stato del
    flusso, le fonti con i pesi e i dati mancanti. Con l'opzione R5.5.5 accesa lo stato del flusso porta anche
    l'esposizione aggregata long e short degli altri flussi del conto (ADR
    esposizione-degli-altri-flussi-nel-contesto-dell-agente); le altre righe dello stato aggiunte dopo l'ADR 0038
    restano quelle delle loro ADR. Nessun saldo del conto.
- **Costo** in `ModelUsage.cost_usd(prezzi)`: il costo riportato dal fornitore, altrimenti token per prezzo del
  catalogo per milione, altrimenti non disponibile.

## Alternative scartate

- **Lasciare l'ADR 0038 accettata e rimandare alla nuova solo nella rule**: due decisioni in vigore che si
  contraddicono sulla chiusura.
- **Riscrivere la frase nell'ADR 0038**: un'ADR accettata non si riscrive (`CLAUDE.md`).
- **Chiavi della risposta in inglese, scarto dell'intera risposta per una sola decisione errata, prima decisione valida
  fra due sullo stesso asset, prezzi dei modelli scritti nel catalogo**: scartate dall'ADR 0038 per gli stessi motivi,
  che restano validi.

## Conseguenze

- L'ADR 0038 passa a «superata da ADR risposta-contesto-e-costo-dell-agente-con-chiusura-in-percentuale».
- `.claude/rules/context-agent.md` cita questa ADR al posto dell'ADR 0038.
- Il codice non cambia: la regola è già quella integrata con R5.4.1 (`AgentResponse`, `answer_format.py`).

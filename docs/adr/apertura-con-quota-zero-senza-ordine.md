# ADR apertura-con-quota-zero-senza-ordine — Un'apertura con quota 0 non è un'apertura

- Stato: proposta (26 dicembre 2026)
- Requisiti: Bug 777, Task 860; R1.5.4, R1.4.10
- Sostituisce: ADR 0040 nel «porta al minimo» applicato a un'apertura con quota 0; ADR
  eventi-notificabili-di-rischio-e-capitale nell'avviso `opening_blocked` per un'apertura con quota 0
- Collegate: ADR 0065 (ordine del controllo del rischio), ADR inversione-in-due-passi-nel-ciclo;
  `.claude/rules/context-flows.md`
- Verifica: prova

## Contesto e problema

Il modello usa «apri, quota 0» per dire che non apre. Con «porta al minimo» acceso il controllo del rischio tratta la
quota 0 come un valore sotto il minimo dell'exchange e la alza al minimo (R1.5.4): il 26 e 27 novembre 2026 nove
decisioni così sono diventate posizioni da 10 USDC, chiuse al ciclo dopo.

## Fattori decisionali

- Bug 777 (proprietario): un'apertura o un'inversione con quota 0 non genera alcun ordine di apertura, con «porta al
  minimo» acceso o spento; la decisione si registra come non eseguita con il motivo «quota 0: nessuna apertura»; di
  un'inversione con quota 0 resta la sola chiusura; una quota maggiore di 0 sotto il minimo segue R1.5.4 com'è.
- ADR inversione-in-due-passi-nel-ciclo: l'apertura di un'inversione si controlla come ogni apertura, con `RiskCheck`,
  dopo la chiusura.
- `CLAUDE.md`: regole di business nel domain, in un solo punto.

## Opzioni considerate

### 1. Il controllo del rischio blocca per prima cosa un'apertura con quota 0

- Pro: una sola regola nel domain (`RiskCheck`), che vale anche per l'apertura di un'inversione, perché la controlla lo
  stesso `RiskCheck` dopo la chiusura.
- Pro: il motivo resta nel registro come ogni decisione bloccata.

### 2. L'agente scarta le decisioni con quota 0 prima del controllo

- Contro: la decisione sparirebbe dal registro invece di risultare non eseguita col motivo; e l'inversione perderebbe
  anche la chiusura.

## Esito della decisione

Scelta: **opzione 1**.

### Conseguenze

- `RiskCheck` blocca un'apertura con quota 0 prima di ogni altro controllo (sospensione, blocco del lato, confidenza,
  limiti), con il motivo «quota 0: nessuna apertura», con «porta al minimo» acceso o spento: una quota 0 non è una
  dimensione da correggere, è l'assenza di un'operazione. Il motivo si costruisce in un solo punto del domain, accanto
  agli altri motivi di blocco.
- Un'inversione con quota 0 resta una chiusura approvata; la sua apertura, controllata dopo la chiusura, è bloccata con
  lo stesso motivo: nessuna posizione nuova.
- Una quota maggiore di 0 sotto il minimo dell'exchange segue R1.5.4 senza cambiamenti.
- Un'apertura con quota 0 non genera l'avviso delle aperture bloccate (R3.5.1): non è un'apertura voluta dall'agente,
  e l'avviso a ogni ciclo sarebbe rumore. L'esclusione sta dove si scelgono le aperture da avvisare.
- **Specifiche**: gli scenari del Bug 777 entrano in R1.5.4 (worker) in una `Regola` che cita il Bug.

## Ulteriori informazioni

- Bug 777, osservazioni del 26 e 27 novembre 2026.

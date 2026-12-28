---
paths:
  - ".github/**"
  - "deploy/**"
  - "tools/**"
  - "Dockerfile"
  - "cliff.toml"
  - "sonar-project.properties"
---

# Pipeline, rilascio e installazioni

Decisioni in `docs/adr/0001`-`0013`, `0084`, `0113` e `0114`. Requisiti in `specs/E0-esecuzione-verificata/F0.5-*`.

## Struttura a livelli (come Pipelines V3)

- `.github/workflows/<flusso>.yml`: solo trigger, parametri e chiamata all'orchestratore.
- `.github/workflows/reusable-<flusso>.yml`: job, ordine, environment, permessi. Nessun comando
  `run:`: solo `uses:` di action.
- `.github/actions/<tecnologia>-<azione>/action.yml`: l'unico posto con i comandi. Un'operazione si
  definisce una volta sola e si riusa.

## Regole

- Action di terzi solo fissate per hash di commit, con la versione in commento.
- Strumenti scaricati dalle release solo con verifica del checksum.
- Valori dagli input o dai contesti GitHub passano ai comandi sempre via `env:`, mai interpolati
  in `run:`.
- Segreti solo negli environment `dev` e `prod` (o `SONAR_TOKEN`, `CLAUDE_CODE_OAUTH_TOKEN`, `DEPENDABOT_APP_ID` e
  `DEPENDABOT_APP_PRIVATE_KEY` a livello di repository); mai variabili d'ambiente sulla macchina, mai credenziali che
  restano dopo l'esecuzione.
- I segreti che la macchina sa generare nascono sulla macchina (ADR 0015); quelli creati fuori (token del bot
  Telegram) arrivano dal segreto dell'environment via stdin di Tailscale SSH e diventano file 0400 (ADR 0071).
- Permessi minimi per job (`contents: read` salvo necessità dichiarata).
- I nomi dei job di `reusable-quality.yml` sono i controlli obbligatori del ruleset di `main`.
- La revisione AI (`review / revisione`, ADR 0113) giudica ogni pull request con `CLAUDE.md` e le rule che
  la pull request porta e apre un thread per ogni violazione del codice; una modifica alle regole non è una
  violazione. Un suo thread lo chiude solo la revisione stessa, quando la violazione è corretta, o il
  proprietario: mai un agente. Finché un suo thread resta aperto il controllo `review / revisione` fallisce
  (Bug 298).
- Ogni pull request verso `main` collega i suoi work item con `AB#<id>` nella descrizione (`quality / work item`,
  ADR 0084); esente solo `dependabot[bot]`.
- Il deploy usa sempre il digest dell'immagine; la promozione non ricostruisce.
- `tools/` contiene gli script Python della pipeline: fuori dall'esagono, stessi principi di codice,
  unit test in `tests/unit/tools/`. Ogni errore discende da `tools.errors.PipelineError`.
- Workflow validati con actionlint prima del commit.
- Il job `test` esegue ogni test scritto, integrazione contro sistemi veri compresa: il comando di pytest esclude
  solo il marker `pipeline`, nessun test si salta (ADR nessun-test-escluso-o-saltato, ADR
  test-testnet-con-ordini-cancellati, regola verificata in `tests/architecture/`). I sistemi veri chiamati sono la
  testnet Hyperliquid per `orders` e `accounts`, in sola lettura, i fornitori IA, gli endpoint pubblici di Entra ID, il
  Bot API di Telegram e Grafana Cloud con credenziali inventate; le fonti girano su risposte registrate, mai dal vivo (ADR
  fonti-provate-su-risposte-registrate). PostgreSQL e il server SMTP di prova (Mailpit) sono service container del job,
  fissati per digest (ADR test-di-integrazione-degli-adapter-di-sistemi-esterni).

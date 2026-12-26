# ADR integrazione-automatica-degli-aggiornamenti-compatibili-di-dependabot — Integrazione automatica degli aggiornamenti compatibili di Dependabot con il token di una GitHub App

- Stato: proposta (26 dicembre 2026)
- Requisiti: R0.5.5, Task 859
- Collegate: ADR 0004 (controlli di qualità), ADR 0084 (collegamento obbligatorio delle PR ai work item), ADR 0113
  (revisione AI obbligatoria delle pull request), `.github/dependabot.yml`, `.claude/rules/ci.md`
- Sostituisce: la conseguenza dell'ADR 0113 «Le pull request di dependabot e da fork si integrano senza revisione AI: le
  integra il proprietario, a mano», limitatamente alle pull request di Dependabot ammesse da questa ADR
- Verifica: prova

## Contesto e problema

Dependabot apre ogni settimana una pull request per ogni dipendenza aggiornata, in cinque ecosistemi (uv, pip, action,
npm, Docker). Per l'ADR 0113 le integra il proprietario, a mano: il 26 dicembre 2026 il proprietario ha deciso che gli
aggiornamenti compatibili entrino da soli quando superano tutti i controlli obbligatori, che le major restino a mano e
che la promozione in prod resti alla sua approvazione.

Due limiti di GitHub decidono il design. Ciò che il `GITHUB_TOKEN` di un workflow fa non avvia altri workflow: una pull
request integrata da un'integrazione automatica accesa con quel token non avvia `release` sul ramo principale, e un ramo
aggiornato con quel token non riavvia `quality` sulla pull request, che resta ferma. Il ruleset di `main` chiede che il
ramo sia aggiornato al principale prima di integrare: quando una pull request entra, le altre restano indietro, e
Dependabot ribasa da solo solo in caso di conflitto. I workflow avviati da Dependabot ricevono solo i segreti di
Dependabot, non quelli di Actions.

## Fattori decisionali

- Decisione del proprietario, 26 dicembre 2026: integrazione automatica delle patch e minor delle versioni stabili,
  major e versioni instabili a mano, aggiornamenti raggruppati una volta a settimana per ecosistema (le patch; minor e major una per pull request, scelta di
  dettaglio presa in sviluppo perché un 0.x «minor» non trattenga le altre), prod dietro la sua
  approvazione; token di una GitHub App con i segreti a livello di repository, scelta rispetto al solo `GITHUB_TOKEN`.
- ADR 0004: ruleset di `main` con sole pull request, solo squash, tutti i controlli obbligatori.
- ADR 0113: il job `review / revisione` è saltato per `dependabot[bot]`, e il salto soddisfa il controllo obbligatorio.
- ADR 0084: `dependabot[bot]` è esente dal collegamento ai work item.
- `.claude/rules/ci.md`: tre livelli workflow, reusable e action; action di terzi fissate per hash; valori dei contesti
  ai comandi via `env:`; permessi minimi per job; segreti di repository solo `SONAR_TOKEN` e `CLAUDE_CODE_OAUTH_TOKEN`;
  `tools/` con gli stessi principi di codice e unit test in `tests/unit/tools/`.
- `CLAUDE.md`, Sicurezza: mai token personali, mai credenziali che restano dopo l'esecuzione.

## Opzioni considerate

### 1. Workflow periodico, non avviato da Dependabot, con il token di una GitHub App

Un workflow `dependabot` parte a ogni push sul ramo principale, ogni ora e a mano. Genera un token dell'App che dura
un'ora, valuta ogni pull request aperta di `dependabot[bot]` e, se è ammessa, accende l'integrazione automatica per
squash e aggiorna il ramo rimasto indietro.

- Pro: le azioni dell'App avviano i workflow: l'integrazione avvia `release`, l'aggiornamento del ramo riavvia
  `quality`.
- Pro: non essendo avviato da Dependabot riceve i segreti di Actions: i segreti dell'App stanno in un solo posto.
- Pro: ogni integrazione è un push sul ramo principale, che fa ripartire il workflow e aggiorna la pull request
  successiva: le pull request entrano una alla volta.
- Contro: due segreti nuovi a livello di repository, oltre a `SONAR_TOKEN` e `CLAUDE_CODE_OAUTH_TOKEN`.
- Contro: una pull request appena aperta aspetta fino a un'ora la prima valutazione.

### 2. Workflow sulla pull request con `dependabot/fetch-metadata` e il `GITHUB_TOKEN`

- Pro: nessun segreto nuovo, valutazione immediata.
- Contro: l'integrazione non avvia `release` e il ramo aggiornato non riavvia `quality`: scartata dal proprietario.

### 3. Token personale del proprietario

- Contro: `CLAUDE.md` esclude i token personali e le credenziali che restano.

## Esito della decisione

Scelta: **opzione 1**, decisa dal proprietario. È l'unica che, senza token personali, integra, rilascia in dev e
aggiorna i rami da sola.

### Conseguenze

- **Raggruppamento.** `.github/dependabot.yml` dà a ogni ecosistema un gruppo `patch` con `update-types: [patch]`:
  le patch arrivano in una pull request a settimana per ecosistema, ogni minor e ogni major in una propria. Per
  Dependabot un passaggio da 0.28 a 0.29 è «minor»: in un gruppo con le minor lascerebbe a mano l'intero gruppo,
  da solo lascia a mano solo sé stesso. Pianificazione `weekly` invariata.
- **Regola di ammissione** in `tools/dependabot_eligibility.py` (stessi principi di `tools/`, errori da
  `PipelineError`, unit test in `tests/unit/tools/`, scenari di R0.5.5 eseguiti sul modulo). Riceve l'autore come
  argomento e titolo e descrizione della pull request sullo stdin, mai come argomento. Una pull request è ammessa se
  l'autore è `dependabot[bot]`, se riconosce almeno un aggiornamento e se ogni aggiornamento è compatibile.
  - Aggiornamenti riconosciuti nelle righe della descrizione di Dependabot `Bumps [<nome>](<url>) from <da> to <a>.`
    (pull request singola), `Bumps <nome> from <da> to <a>.` e ``Updates `<nome>` from <da> to <a>`` (pull request di
    gruppo); le note di rilascio dentro `<details>` non contano.
  - Una versione è stabile se, tolto un prefisso `v`, è fatta solo di numeri separati da punti. La parte compatibile è
    la major se è almeno 1, altrimenti major e minor. Un aggiornamento è compatibile se le due versioni sono stabili e
    hanno la stessa parte compatibile. Un digest non è una versione: gli aggiornamenti delle immagini di base restano a
    mano.
  - Esce con 0 e stampa `ammessa` se è ammessa, con 0 e stampa `a mano` con il motivo se non lo è: una pull request
    non ammessa non è un errore della pipeline.
- **Workflow** `.github/workflows/dependabot.yml` (trigger `push` su `main`, `schedule` orario, `workflow_dispatch`,
  `concurrency` unica senza cancellazione), orchestratore `.github/workflows/reusable-dependabot.yml` con un job
  `integrazione` (`permissions: contents: read`, perché agisce con il token dell'App), action
  `.github/actions/dependabot-auto-merge/action.yml` con i comandi: genera il token con
  `actions/create-github-app-token` fissata per hash (`acaece7d8da19e4b5d04e168913c70a76932682e`, v3.5.0); elenca le
  pull request aperte di `dependabot[bot]` verso `main` con `gh api`; per ogni pull request ammessa accende
  l'integrazione automatica per squash con `gh pr merge <n> --auto --squash`, e se `mergeable_state` è `behind`
  chiama `gh api -X PUT repos/<repo>/pulls/<n>/update-branch`. Titoli, descrizioni e numeri passano ai comandi via `env:` o stdin.
- **Segreti** a livello di repository `DEPENDABOT_APP_ID` e `DEPENDABOT_APP_PRIVATE_KEY`, della GitHub App del
  proprietario installata solo su questo repository con i permessi Contents, Pull requests e Workflows in scrittura: Workflows serve per aggiornare e integrare i rami che
  toccano `.github/workflows`, come gli aggiornamenti delle action. Il token chiede solo questi tre permessi. La rule
  `ci.md` li aggiunge ai segreti di repository ammessi. Il token dell'App dura un'ora e nasce a ogni esecuzione.
- `tools/work_item_link.py`: il commento su Dependabot «never integrated without review» diventa coerente con questa
  ADR; l'esenzione resta.
- Il job `review / revisione` resta saltato per `dependabot[bot]` anche quando il ramo lo aggiorna l'App, perché
  l'autore della pull request non cambia: la revisione AI non giudica gli aggiornamenti delle dipendenze, i controlli
  obbligatori sì.
- Ogni integrazione automatica rilascia in dev; la promozione in prod resta dietro l'approvazione del proprietario
  (ADR 0001, ADR 0002). Più integrazioni in un giorno riavviano dev più volte: il raggruppamento settimanale le limita.
- Un controllo obbligatorio rosso lascia la pull request aperta: tocca al proprietario, come oggi.
- Finché i due segreti non esistono il workflow fallisce al primo passo senza toccare le pull request.

## Ulteriori informazioni

- Decisione del proprietario in chat, 26 dicembre 2026.
- GitHub: un'azione del `GITHUB_TOKEN` non avvia nuovi workflow, salvo `workflow_dispatch` e `repository_dispatch`.

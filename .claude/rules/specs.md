---
paths:
  - "specs/**"
---

# Specifiche Gherkin

- Percorso: `specs/E<n>-<slug>/F<n>.<m>-<slug>/R<n>.<m>.<k>-<slug>/<sistema>/R<n>.<m>.<k>-<slug>.feature`, con
  `<sistema>` fra `api`, `worker`, `dashboard`, `forecaster` e `mcp`: una cartella per sistema sotto la cartella della User
  Story, almeno un file per User Story, nessun `.feature` fuori da una cartella di sistema (ADR
  scenari-per-sistema-sotto-la-user-story, verificata da `tests/architecture/`).
- Sistema di uno scenario: il container che realizza il comportamento. Uno scenario sui casi d'uso sta nel sistema
  la cui composition monta il caso d'uso (`api` o `worker`), uno scenario della pagina in `dashboard`, uno del servizio
  di previsione in `forecaster`, uno degli strumenti del server MCP in `mcp` (ADR
  server-mcp-in-un-container-proprio-con-accesso-entra). Uno scenario sta in un solo file e lo esegue un solo runner.
- Ogni file della User Story ripete `# language: it`, il tag, la `Funzionalità` e la narrativa; sulla board gli AC
  sono gli scenari di ogni sistema, sotto il nome del sistema.
- `# language: it` in prima riga; tag `@R<n>.<m>.<k>`; `Funzionalità: R<n>.<m>.<k> <titolo>`.
- Narrativa `Come` / `Voglio` / `Perché`, poi note e `Fuori ambito:`. Le descrizioni di Epic e Feature
  stanno sulla board, non in file.
- Il requisito dice il COSA: nessun dettaglio tecnico (tabelle, classi, endpoint) negli scenari.
- **Ogni funzionalità ha anche la sua parte MCP** (decisione del proprietario, 28 dicembre 2026): un requisito che
  legge o cambia dati dell'utente dalla dashboard o dall'API lo fa anche con gli strumenti MCP, con gli stessi casi
  d'uso, gli stessi controlli e sempre con l'accesso Entra dell'utente (nessuno strumento senza autenticazione). La
  narrativa lo dice e il file `mcp/` della User Story ha almeno uno scenario dello strumento e uno della richiesta
  senza accesso rifiutata. Non serve che chi scrive il requisito lo chieda: la parte MCP manca solo dove la narrativa
  dice perché (es. una cosa che esiste solo nella pagina, come la disposizione su telefono).
- Linguaggio di business italiano; termini tecnici in inglese quando non serve tradurli (`tenant`).
- Ogni scenario ha almeno un `Allora` verificabile; nessun criterio di accettazione in prosa.
- Nessun `@wip`: il `.feature` entra in `specs/` con il lavoro che consegna la User Story, e un requisito
  non pianificato resta solo sulla board (ADR nessun-test-escluso-o-saltato). `@pipeline` su scenario o
  `Funzionalità` provati solo da un'esecuzione reale della pipeline, con il link alla run nella PR.
- Ogni file si valida con il parser Gherkin ufficiale prima del commit.
- Dopo una modifica si riallinea la User Story sulla board (titolo, narrativa, criteri di accettazione).
- `docs/requirements.md` è il raw di partenza: non si aggiorna, la fonte di verità sono questi file.

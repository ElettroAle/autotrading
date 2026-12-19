# ADR immagini-di-base-aggiornate-alla-glibc-corretta — Immagini di base aggiornate alla glibc corretta

- Stato: proposta (19 dicembre 2026)
- Requisiti: Bug 842, Task 843
- Collegate: ADR 0006 (immagine base Chainguard Python), ADR 0116 e ADR 0117 (immagine della dashboard), ADR
  eccezioni-delle-vulnerabilita-dell-immagine-con-scadenza, `.github/actions/trivy-scan/action.yml`
- Verifica: prova

## Contesto e problema

Il controllo `quality / vulnerabilità` analizza con Trivy le immagini candidate di ogni PR e trova CVE-2026-136270
(HIGH) nella glibc 2.44-r32 di tutte le immagini Chainguard fissate nel `Dockerfile`: Python `latest` e `latest-dev`
(immagine di `api`, `worker` e `migrate` e immagine del `forecaster`) e Node `latest` e `latest-dev` (immagine della
`dashboard`). L'immagine Node ha anche CVE-2026-143945 (HIGH) in Node.js 26.15.0. Wolfi corregge la glibc dalla
2.44-r34 e Node.js dalla 26.15.1, e le immagini Chainguard ricostruite le contengono già. Ogni PR resta rossa finché i
digest non cambiano: va deciso come togliere il blocco.

## Fattori decisionali

- ADR 0006: le immagini Chainguard sono fissate per digest nel `Dockerfile`; un digest nuovo entra con una PR che la
  pipeline verifica.
- ADR eccezioni-delle-vulnerabilita-dell-immagine-con-scadenza: un'eccezione in `.trivyignore` vale solo finché
  l'immagine base non contiene la correzione; quando la contiene si aggiorna il digest.
- `.claude/rules/ci.md` e ADR 0004: qualunque vulnerabilità trovata nell'immagine blocca.

## Opzioni considerate

### 1. Digest nuovi per tutte le immagini Chainguard, `latest` e `latest-dev` insieme

- Pro: toglie le vulnerabilità invece di nasconderle; è il percorso che l'ADR 0006 prevede.
- Pro: fase di build e immagine finale restano alla stessa versione di Python e di Node, che ciò che si copia dalla
  build richiede.
- Contro: porta con sé anche gli altri aggiornamenti del giorno delle immagini Chainguard.

### 2. Digest nuovi solo per le immagini finali `latest`

- Pro: cambia solo le immagini analizzate.
- Contro: build e finale possono divergere di versione, e ciò che si costruisce con l'una gira sull'altra.

### 3. Eccezioni temporanee in `.trivyignore`

- Pro: nessun cambiamento delle immagini.
- Contro: l'ADR eccezioni-delle-vulnerabilita-dell-immagine-con-scadenza le ammette solo quando nessun digest
  corretto esiste; qui esiste, e le vulnerabilità resterebbero in produzione.

## Esito della decisione

Scelta: **opzione 1**. Rispetta tutti i fattori: la correzione esiste, quindi si aggiornano i digest invece di
aggiungere eccezioni, e build e finale si aggiornano insieme perché ciò che si costruisce resti coerente con ciò che lo
esegue.

### Conseguenze

- Le sei righe `FROM cgr.dev/chainguard/` del `Dockerfile` portano i digest del giorno.
- La prova `tests/architecture/test_base_images_with_corrected_glibc.py` verifica che ogni immagine Chainguard sia
  fissata per digest, che nessun digest sia uno di quelli con la glibc 2.44-r32, che le fasi con la stessa immagine e
  lo stesso tag abbiano lo stesso digest e che `.trivyignore` non escluda CVE-2026-136270 né CVE-2026-143945; il
  controllo `quality / vulnerabilità` conferma con Trivy che le CVE non ci sono nelle immagini candidate.
- Nessuna voce nuova in `.trivyignore`.

## Ulteriori informazioni

- Bug: [#842 - Bug: immagini di base con glibc vulnerabile (CVE-2026-136270)]
- Emerso sulla PR 361 ([#840 - R6.6.5 Piattaforma raggiungibile da internet]).

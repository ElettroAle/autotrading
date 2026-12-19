# ADR immagine-python-di-base-aggiornata-alla-glibc-corretta — Immagine Python di base aggiornata alla glibc corretta

- Stato: proposta (19 dicembre 2026)
- Requisiti: Bug 842, Task 843
- Collegate: ADR 0006 (immagine base Chainguard Python), ADR eccezioni-delle-vulnerabilita-dell-immagine-con-scadenza,
  `.github/actions/trivy-scan/action.yml`
- Verifica: prova

## Contesto e problema

Il controllo `quality / vulnerabilità` analizza con Trivy le immagini candidate di ogni PR e trova CVE-2026-136270
(HIGH) nella glibc 2.44-r32 dell'immagine finale `cgr.dev/chainguard/python:latest@sha256:132d5a4b…`, fissata nel
`Dockerfile` per l'immagine di `api`, `worker` e `migrate` e per quella del `forecaster`. Wolfi la corregge dalla
2.44-r34 e l'immagine Chainguard ricostruita la contiene già. Ogni PR resta rossa finché il digest non cambia: va
deciso come togliere il blocco.

## Fattori decisionali

- ADR 0006: le immagini Chainguard Python `latest` e `latest-dev` sono fissate per digest nel `Dockerfile`; un digest
  nuovo entra con una PR che la pipeline verifica.
- ADR eccezioni-delle-vulnerabilita-dell-immagine-con-scadenza: un'eccezione in `.trivyignore` vale solo finché
  l'immagine base non contiene la correzione; quando la contiene si aggiorna il digest.
- `.claude/rules/ci.md` e ADR 0004: qualunque vulnerabilità trovata nell'immagine blocca.

## Opzioni considerate

### 1. Digest nuovi per `latest` e `latest-dev`

- Pro: toglie la vulnerabilità invece di nasconderla; è il percorso che l'ADR 0006 prevede.
- Pro: fase di build e immagine finale restano alla stessa versione di Python, che il `.venv` copiato richiede.
- Contro: porta con sé anche gli altri aggiornamenti del giorno dell'immagine Chainguard.

### 2. Digest nuovo solo per l'immagine finale `latest`

- Pro: cambia solo l'immagine analizzata.
- Contro: build e finale possono divergere di versione di Python, e il `.venv` costruito con l'una gira sull'altra.

### 3. Eccezione temporanea in `.trivyignore`

- Pro: nessun cambiamento dell'immagine.
- Contro: l'ADR eccezioni-delle-vulnerabilita-dell-immagine-con-scadenza la ammette solo quando nessun digest corretto
  esiste; qui esiste, e la vulnerabilità resterebbe in produzione.

## Esito della decisione

Scelta: **opzione 1**. Rispetta tutti i fattori: la correzione esiste, quindi si aggiorna il digest invece di
aggiungere un'eccezione, e build e finale si aggiornano insieme perché il `.venv` resti coerente con il Python che lo
esegue.

### Conseguenze

- Le quattro righe `FROM cgr.dev/chainguard/python` del `Dockerfile` portano i digest del giorno.
- La prova `tests/architecture/test_python_base_image_with_corrected_glibc.py` verifica che ogni immagine Chainguard
  Python sia fissata per digest, che nessun digest sia uno di quelli con la glibc 2.44-r32, che le fasi con lo stesso
  tag abbiano lo stesso digest e che `.trivyignore` non escluda CVE-2026-136270; il controllo `quality /
  vulnerabilità` conferma con Trivy che la CVE non c'è nelle immagini candidate.
- Nessuna voce nuova in `.trivyignore`.

## Ulteriori informazioni

- Bug: [#842 - Bug: immagine Python di base con glibc vulnerabile (CVE-2026-136270)]
- Emerso sulla PR 361 ([#840 - R6.6.5 Piattaforma raggiungibile da internet]).

# ADR requisiti-di-provisioning-con-setuptools-compilati-da-uv — Requisiti di provisioning compilati da uv con setuptools

- Stato: proposta (19 dicembre 2026)
- Requisiti: Bug 844, Task 845
- Collegate: ADR 0008 (installazioni OVH Public Cloud dalla pipeline), ADR 0144 (il provisioning ridimensiona la
  macchina esistente), `.github/actions/ovh-setup/action.yml`, `.github/dependabot.yml`
- Verifica: prova

## Contesto e problema

`deploy/provision/requirements.txt` fissa con gli hash il client OpenStack che la pipeline installa con
`uv pip install --require-hashes` prima di ogni rilascio (ADR 0144). `pbr`, dipendenza del client, richiede
`setuptools`: se il file non lo contiene con il suo hash, l'installazione fallisce. Il file non dichiara come è stato
generato, e Dependabot, aggiornandolo il 17 dicembre 2026 (PR 337), l'ha rigenerato con le opzioni predefinite di
`pip-compile`, che escludono `setuptools` come pacchetto «non sicuro». Da allora nessun rilascio arriva a dev. Va deciso
come il file contiene `setuptools` anche dopo i prossimi aggiornamenti di Dependabot.

## Fattori decisionali

- ADR 0008: il client OpenStack si installa nella pipeline da requisiti fissati con gli hash, su Python 3.14.
- `.github/dependabot.yml`: Dependabot aggiorna `deploy/provision` ogni settimana (ecosistema `pip`).
- `CLAUDE.md`, sezione Stack: `uv` è lo strumento dei pacchetti del progetto.
- Nessuna decisione scritta copre il comando che genera il file.

## Opzioni considerate

### 1. File generato da `uv pip compile`, con l'intestazione del comando

- Pro: `uv pip compile` include `setuptools` per impostazione predefinita, e Dependabot, che legge l'intestazione del
  file, lo rigenera con lo stesso comando.
- Pro: `uv` è già lo strumento del progetto e della pipeline.
- Contro: dipende dal fatto che Dependabot riconosca l'intestazione di `uv`.

### 2. File generato da `pip-compile --allow-unsafe`, con l'intestazione del comando

- Pro: Dependabot riconosce l'opzione e la conserva.
- Contro: introduce `pip-tools`, uno strumento che il progetto non usa.

### 3. Installazione senza `--require-hashes`

- Pro: nessun file da tenere coerente.
- Contro: l'ADR 0008 vuole requisiti verificati con gli hash; un pacchetto alterato entrerebbe nella pipeline che
  tiene le credenziali OVH.

## Esito della decisione

Scelta: **opzione 1**. Rispetta l'ADR 0008 e usa lo strumento del progetto; l'intestazione dichiara il comando, così
chi rigenera il file, persona o Dependabot, ottiene lo stesso contenuto con `setuptools`.

### Conseguenze

- `deploy/provision/requirements.txt` comincia con l'intestazione di `uv pip compile` (`--generate-hashes`,
  `--python-version 3.14`) e contiene `setuptools` con i suoi hash.
- Una prova di architettura verifica che il file dichiari il comando `uv pip compile` con `--generate-hashes` e che
  ogni pacchetto fissato abbia un hash, `setuptools` compreso: un aggiornamento che lo togliesse è rosso nella PR,
  prima di rompere il rilascio.

## Ulteriori informazioni

- Bug: [#844 - Bug: rilascio fermo per setuptools mancante nei requisiti di provisioning]

# ADR stato-del-proxy-oauth-cifrato-su-un-volume — Stato del proxy OAuth del server MCP cifrato su un volume

- Stato: accettata (19 dicembre 2026)
- Requisiti: US 846 R6.6.6, Task 848
- Collegate: ADR server-di-autorizzazione-mcp-con-il-proxy-oauth-di-fastmcp, ADR 0015 (segreti di servizio generati
  sulla macchina)
- Verifica: prova

## Contesto e problema

Il proxy OAuth del server MCP deve ricordare i client registrati, i codici di autorizzazione e i token, compresi i token
Entra a monte. Ogni PR integrata produce un rilascio che ricrea il container `mcp`: uno stato perso costringe tutti i
client a registrarsi e a rifare il login. Va deciso dove vive lo stato e come è protetto.

## Fattori decisionali

- `CLAUDE.md`, «Sicurezza»: mai segreti in variabili d'ambiente, solo file montati in sola lettura.
- ADR 0015: i segreti di servizio si generano sulla macchina e non la lasciano.
- `CLAUDE.md`, regola delle dipendenze: un adapter è una sola tecnologia; PostgreSQL appartiene a
  `adapters/outbound/sqlalchemy`.

## Opzioni considerate

### 1. Volume Docker dedicato, stato cifrato con una chiave in un file segreto

- Pro: sopravvive ai rilasci; nessuna tecnologia nuova nella cartella `mcp`; un volume copiato senza la chiave non
  rivela token.
- Contro: un volume in più nel compose e nel backup.

### 2. PostgreSQL

- Pro: stesso database del resto, già salvato.
- Contro: porterebbe PostgreSQL nella cartella `mcp`, contro «un adapter = una tecnologia»; servirebbe una porta e un
  adapter `sqlalchemy` per un archivio chiave-valore della libreria.

### 3. Solo memoria

- Pro: nulla da gestire.
- Contro: a ogni rilascio tutti i client rifanno registrazione e login.

## Esito della decisione

Scelta: **opzione 1**. È l'unica che sopravvive ai rilasci senza violare la separazione delle tecnologie.

- Volume `mcp-authorization` montato in scrittura nel container `mcp`, che resta `read_only` per il resto.
- Chiave in `MCP_AUTHORIZATION_KEY_FILE`, file segreto generato sulla macchina da `deploy/prepare-installation.sh`
  come gli altri segreti di servizio; firma i token del proxy e cifra lo stato.

### Conseguenze

- Perdere la chiave invalida i token emessi: i client rifanno il login, nessun dato della piattaforma si perde.
- Prova di architettura: lo stato del proxy passa dal cifratore e la chiave arriva solo da file.

# ADR installazioni-raggiungibili-da-internet-con-tailscale-funnel — API, dashboard e server MCP raggiungibili da internet con Tailscale Funnel

- Stato: accettata (19 dicembre 2026); la prova con gli scenari `@pipeline` di R6.6.5 e R6.6.5 come motivo sostituiti
  dall'ADR raggiungibilita-delle-installazioni-affidata-a-tailscale (28 dicembre 2026)
- Requisiti: US 840 R6.6.5 (Task 841)
- Collegate: sostituisce la decisione «non accettano connessioni da Internet, si raggiungono solo dal tailnet» per
  l'HTTPS e l'alternativa scartata «Tailscale Funnel» dell'ADR 0013, e l'alternativa scartata «Esposizione su
  internet» dell'ADR server-mcp-in-un-container-proprio-con-accesso-entra; ADR 0117, ADR 0118
- Verifica: prova

## Contesto e problema

R6.6.5 chiede che dashboard, API e server MCP si raggiungano anche da fuori la rete privata dell'installazione, agli
indirizzi di oggi, mentre l'accesso amministrativo resta nel tailnet. Tailscale Serve li espone oggi sulla porta 443 del
nome `autotrading-<ambiente>.<tailnet>.ts.net`, su tre percorsi (`/`, `/dashboard`, `/mcp` con i metadati RFC 9728),
raggiungibili solo dal tailnet. Va deciso come renderli pubblici senza aprire la macchina.

## Fattori decisionali

- ADR 0013 (accettata): il progetto OVH non può aprire porte in ingresso (quota 0 di security group, gruppo `default`
  senza regole in ingresso, porta pubblica senza security group rifiutata); la macchina apre lei la connessione verso
  Tailscale; accesso amministrativo con Tailscale SSH. Il proprietario ne sostituisce la parte sull'HTTPS dal solo
  tailnet (19 dicembre 2026, in chat: «porta tutto pubblico»).
- ADR server-mcp-in-un-container-proprio-con-accesso-entra e ADR 0016: API e server MCP accettano solo un token Entra
  con il ruolo Utente; i metadati RFC 9728 dichiarano la risorsa `MCP_PUBLIC_URL`.
- ADR 0117 e ADR 0118: la dashboard sta su `/dashboard` dello stesso nome HTTPS dell'API e il suo login Entra ha quel
  nome come indirizzo di ritorno.
- `CLAUDE.md`, «Sicurezza»: il deploy passa sempre dalla pipeline; nessun segreto nuovo.
- Tailscale Funnel si accende per porta, non per percorso, solo sulle porte 443, 8443 e 10000.

## Opzioni considerate

1. **Funnel sulla porta 443, con tutti e tre i percorsi.**
   - Pro: indirizzi, login Entra della dashboard, `MCP_PUBLIC_URL` e controllo di salute della pipeline non cambiano;
     nessuna porta in più; la macchina resta chiusa.
   - Contro: nessun filtro né limite di frequenza davanti all'applicazione; la banda di Funnel è limitata da Tailscale.
2. **Solo il server MCP su Funnel, sulla porta 8443.**
   - Pro: API e dashboard restano nel tailnet.
   - Contro: l'indirizzo del server MCP cambia e porta una porta che alcune reti e alcuni client non raggiungono; non
     soddisfa R6.6.5, che vuole anche dashboard e API da internet.
3. **Cloudflare Tunnel.**
   - Pro: filtro delle richieste, limiti di frequenza, protezione dal traffico anomalo.
   - Contro: serve un dominio proprio e un secondo fornitore; cambiano gli indirizzi e la registrazione Entra.
4. **Porta pubblica su OVH.**
   - Pro: nessun intermediario.
   - Contro: impossibile con la quota del progetto (ADR 0012, ADR 0013).

## Esito della decisione

Scelta: **opzione 1**. È l'unica che soddisfa R6.6.5 senza cambiare indirizzi, registrazioni Entra e pipeline, e senza
aprire la macchina.

- `deploy/configure-serve.sh`, a ogni rilascio, e `deploy/cloud-init.yaml`, alla creazione, pubblicano con
  `tailscale funnel` sulla porta 443 l'API su `/`, la dashboard su `/dashboard`, il server MCP su `/mcp` e i suoi
  metadati sul loro percorso. Nessun altro ingresso e nessun'altra porta.
- `deploy/tailscale/policy.hujson` (applicata a mano dal proprietario): attributo `funnel` per `tag:autotrading-dev` e
  `tag:autotrading-prod`. Le regole del tailnet non cambiano: l'SSH resta solo dal tailnet.
- La macchina non cambia: nessuna porta pubblicata, `ufw` come prima; le richieste da internet arrivano dentro la
  connessione che `tailscaled` apre in uscita.

### Conseguenze

- Da internet si leggono senza accesso la dashboard statica, `/health` dell'API, la pagina Swagger e lo schema OpenAPI
  (`/docs`, `/openapi.json`) e i metadati del server MCP. Ogni dato e ogni operazione restano dietro il token Entra
  con il ruolo Utente; l'isolamento dei tenant non cambia.
- Un token Entra rubato basta per operare sui flussi da qualunque rete: il proprietario impone su Entra
  l'autenticazione a più fattori con l'accesso condizionato, fuori dal repository.
- Nessun limite di frequenza davanti ai servizi: un traffico anomalo colpisce i container `api`, `dashboard` e `mcp`,
  ciascuno col suo limite di memoria. Un limite di frequenza è un lavoro a parte.
- Prima del primo rilascio la policy con l'attributo `funnel` va applicata, altrimenti `configure-serve.sh` fallisce e
  il rilascio si ferma.
- Il nome `.ts.net` è già nei registri pubblici dei certificati (ADR 0013): da ora risponde a chiunque.
- I connettori di claude.ai richiedono in più una registrazione Entra con il loro indirizzo di ritorno: fuori da questa
  decisione.

## Prove

- `tests/architecture/test_mcp_server.py`, prove `test_adr_installazioni_raggiungibili_da_internet_*`: le installazioni
  pubblicano con Funnel sulla 443 esattamente API, dashboard, server MCP e metadati, nessun ingresso resta solo su
  Serve e nessuno usa un'altra porta; la policy del tailnet dà l'attributo `funnel` alle installazioni.
- Gli scenari `@pipeline` di R6.6.5 si provano con la run del rilascio in dev.

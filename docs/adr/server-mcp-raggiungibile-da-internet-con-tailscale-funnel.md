# ADR server-mcp-raggiungibile-da-internet-con-tailscale-funnel — Server MCP raggiungibile da internet con Tailscale Funnel sulla porta 8443

- Stato: proposta (19 dicembre 2026)
- Requisiti: US 840 R6.6.5 (Task 841)
- Sostituisce: per il solo server MCP, la decisione «non accettano connessioni da Internet, si raggiungono solo dal
  tailnet» e l'alternativa scartata «Tailscale Funnel» dell'ADR 0013; la parte «Container e rete» (Tailscale Serve su
  `/mcp` dello stesso nome dell'API) e l'alternativa scartata «Esposizione su internet» dell'ADR
  server-mcp-in-un-container-proprio-con-accesso-entra. Il resto delle due ADR resta in vigore.
- Collegate: ADR 0013, ADR 0117 (dashboard sul suo percorso), ADR server-mcp-in-un-container-proprio-con-accesso-entra,
  ADR impostazioni-entra-dell-accesso-mcp-riproducibili; `.claude/rules/ci.md`, `.claude/rules/tech-mcp.md`
- Verifica: prova (`tests/architecture/test_mcp_server.py`) e run della pipeline che rilascia in dev

## Contesto e problema

Il server MCP si raggiunge solo dai dispositivi del tailnet. Gli agenti che girano nel cloud, come i connettori di
claude.ai e le sessioni cloud di Claude Code, non stanno nel tailnet e non possono usarlo. Il server è già un resource
server OAuth: ogni richiesta porta un token Entra, verificato come nell'API, e senza il ruolo Utente è rifiutata.

Il progetto OVH non può aprire porte in ingresso (ADR 0013: quota 0 di security group, gruppo `default` senza regole in
ingresso, porta pubblica senza security group rifiutata). Tailscale Serve espone oggi API, dashboard e server MCP sulla
stessa porta HTTPS 443 del nome `autotrading-<ambiente>.<tailnet>.ts.net`, su tre percorsi. Tailscale Funnel rende
pubblico un ingresso di Serve, ma si accende per porta, non per percorso, e solo sulle porte 443, 8443 e 10000.

## Fattori decisionali

- Decisione del proprietario (19 dicembre 2026, in chat): aprire su internet solo il server MCP, perché è autenticato;
  API e dashboard restano nel tailnet. Preoccupazione esplicita: non mettere a rischio l'infrastruttura OVH.
- Nessuna modifica a OVH, nessun costo, nessun segreto nuovo, deploy solo dalla pipeline.
- La specifica MCP vuole i metadati RFC 9728 sullo stesso host e porta della risorsa.

## Decisione

- Il server MCP e i suoi metadati RFC 9728 passano dalla porta 443 alla porta **8443** dello stesso nome `.ts.net`, con
  **Tailscale Funnel**: `https://autotrading-<ambiente>.<tailnet>.ts.net:8443/mcp`, raggiungibile da internet e dal
  tailnet. La porta 443, con API e dashboard, resta solo nel tailnet.
- `deploy/configure-serve.sh`, a ogni rilascio, azzera la configurazione di Serve (`serve reset`) e la riscrive intera:
  API su `/` e dashboard su `/dashboard` della porta 443 con Serve, server MCP e metadati della porta 8443 con Funnel.
  Così l'ingresso `/mcp` sulla 443 delle installazioni esistenti sparisce e lo script resta ripetibile. Lo stesso
  insieme di ingressi sta in `deploy/cloud-init.yaml`.
- `MCP_PUBLIC_URL` (variabile degli environment GitHub, impostata dal proprietario) diventa
  `https://autotrading-<ambiente>.<tailnet>.ts.net:8443/mcp`: è la risorsa che i metadati dichiarano.
- Policy del tailnet (`deploy/tailscale/policy.hujson`, applicata a mano dal proprietario): attributo `funnel` per
  `tag:autotrading-dev` e `tag:autotrading-prod`; i dispositivi del proprietario raggiungono anche la porta 8443.
- La macchina non cambia: nessuna porta pubblicata in più, `ufw` come prima. Le richieste da internet arrivano ai
  server di Tailscale e raggiungono la macchina dentro la connessione che `tailscaled` apre in uscita.

## Alternative scartate

- **Funnel sulla porta 443**: apre insieme API e dashboard, che il proprietario vuole tenere nel tailnet.
- **Cloudflare Tunnel**: davanti avrebbe firewall applicativo e limiti di frequenza, ma serve un dominio proprio e un
  secondo fornitore.
- **Porta pubblica su OVH**: impossibile con la quota del progetto (ADR 0012, ADR 0013).

## Conseguenze

- Da internet si vedono solo il server MCP e i suoi metadati. Ogni strumento resta dietro il token Entra con il
  ruolo Utente; l'isolamento dei tenant non cambia.
- Un token Entra rubato basta per operare sui flussi anche da fuori dal tailnet: il proprietario impone su Entra
  l'autenticazione a più fattori con le regole di accesso condizionato (fuori dal repository).
- Nessun limite di frequenza davanti al server: un traffico anomalo colpisce il container `mcp`, che ha il suo limite
  di memoria e non tocca `worker` e database oltre le letture autenticate. Un limite di frequenza è un lavoro a parte.
- Prima del primo rilascio la policy del tailnet con l'attributo `funnel` va applicata, altrimenti `configure-serve.sh`
  fallisce e il rilascio si ferma; `MCP_PUBLIC_URL` va aggiornata insieme.
- I client MCP già configurati cambiano indirizzo: `…ts.net:8443/mcp` al posto di `…ts.net/mcp`.
- Il nome `.ts.net` diventa raggiungibile da internet sulla porta 8443; la banda di Funnel è limitata da Tailscale,
  sufficiente per il traffico degli strumenti.
- I connettori di claude.ai richiedono in più una registrazione Entra con l'indirizzo di ritorno di claude.ai: è fuori
  da questa decisione.

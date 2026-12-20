# ADR server-di-autorizzazione-mcp-con-il-proxy-oauth-di-fastmcp — Server di autorizzazione MCP con il proxy OAuth di FastMCP davanti a Entra

- Stato: accettata (19 dicembre 2026)
- Requisiti: US 846 R6.6.6, Task 847
- Sostituisce: la regola «il server è solo resource server, non emette token» dell'ADR
  server-mcp-in-un-container-proprio-con-accesso-entra; l'unico redirect `http://localhost/callback` del client MCP
  dell'ADR impostazioni-entra-dell-accesso-mcp-riproducibili; la libreria `mcp` del server MCP in
  `.claude/rules/tech-mcp.md` e in `CLAUDE.md`
- Collegate: ADR 0016 (autenticazione OIDC), ADR 0015 (segreti di servizio generati sulla macchina), ADR
  installazioni-raggiungibili-da-internet-con-tailscale-funnel, ADR stato-del-proxy-oauth-cifrato-su-un-volume
- Verifica: prova

## Contesto e problema

Il server MCP è oggi solo resource server: i metadati RFC 9728 indicano Entra come server di autorizzazione, e il
client usa un client id preregistrato (`autotrading-mcp-dev`) con l'unico redirect `http://localhost/callback`. Entra
non supporta né la registrazione dinamica dei client (RFC 7591) né il documento di metadati del client che la
specifica MCP prevede. Un client che gira sul computer dell'utente funziona; un servizio web come claude.ai rimanda a un
proprio indirizzo e Entra lo rifiuta (`AADSTS50011`, 19 dicembre 2026). Ogni servizio andrebbe registrato a mano, e il
server MCP non mantiene ciò per cui esiste: collegare qualunque client con le sole credenziali dell'utente (R6.6.6).

## Fattori decisionali

- Decisione del proprietario (19 dicembre 2026, in chat): un client MCP qualunque si collega con il solo indirizzo e
  l'accesso Entra dell'utente, senza registrazioni a mano; un componente già pronto, non un server di autorizzazione
  scritto da zero; approvato il design con il proxy OAuth di FastMCP.
- ADR 0016 e `.claude/rules/context-tenancy.md`: identità, ruolo Utente e tenant vengono da Entra; un token senza il
  ruolo Utente è rifiutato senza creare un tenant (R0.1.1).
- ADR impostazioni-entra-dell-accesso-mcp-riproducibili: le impostazioni Entra stanno nello script
  `deploy/entra/configure-mcp-access.sh` lanciato dal proprietario; la pipeline non tocca Entra. Resta in vigore, cambia
  solo il redirect che lo script imposta.
- `CLAUDE.md`, regola delle dipendenze: una libreria di un sistema si importa solo nella cartella del suo adapter.

## Opzioni considerate

### 1. Proxy OAuth di FastMCP nel container `mcp`

- Pro: componente già pronto per Entra (`OAuthProxy`), con registrazione dinamica, documento di metadati del client,
  PKCE e pagina di consenso; nessun container in più.
- Pro: accetta un verificatore di token proprio, quindi il token Entra resta verificato da `AccessTokenVerifierPort`.
- Contro: il server MCP passa dalla libreria ufficiale `mcp` a `fastmcp`; la classe server e i test di sessione cambiano.

### 2. Keycloak davanti a Entra

- Pro: server di autorizzazione completo e indipendente dal server MCP.
- Contro: un container e un database in più da gestire e proteggere, per una piattaforma personale.

### 3. Servizio di identità gestito da terzi con registrazione dinamica

- Pro: nulla da gestire.
- Contro: login e token passano da un fornitore esterno in più; costo e dipendenza.

### 4. Restare resource server e registrare a mano i servizi web

- Pro: nessun codice.
- Contro: è il problema da risolvere: ogni servizio web nuovo richiede una modifica a Entra.

## Esito della decisione

Scelta: **opzione 1**. Soddisfa la decisione del proprietario con un componente pronto e senza servizi in più, e
lascia a Entra identità e ruoli.

- `adapters/inbound/mcp` usa `fastmcp`: stessi strumenti, viste e risultati d'errore; cambia la classe server.
- Il server MCP è server di autorizzazione per i client: indirizzi OAuth sotto `/mcp` (`/mcp/register`,
  `/mcp/authorize`, `/mcp/token`, `/mcp/auth/callback`, pagina di consenso), metadati RFC 8414 su
  `/.well-known/oauth-authorization-server/mcp`, metadati RFC 9728 della risorsa che indicano il server MCP stesso.
- Il login va su Entra con la registrazione `autotrading-mcp-dev`, client pubblico con PKCE, scope dell'API; il suo
  unico redirect diventa `https://<nome>/mcp/auth/callback`, impostato da `deploy/entra/configure-mcp-access.sh`.
- La pagina di consenso è sempre attiva: un client riceve un token solo se l'utente lo autorizza.
- Il client riceve un token firmato dal server MCP. A ogni richiesta il token Entra che gli corrisponde passa da
  `AccessTokenVerifierPort`: senza il ruolo Utente 403 senza tenant creato, poi `ResolveTenantUseCase` come oggi.

### Conseguenze

- Funnel pubblica anche `/.well-known/oauth-authorization-server/mcp` verso il container `mcp`.
- `.claude/rules/tech-mcp.md` e `CLAUDE.md` nominano `fastmcp`; l'ADR server-mcp-in-un-container-proprio-con-accesso-entra
  e l'ADR impostazioni-entra-dell-accesso-mcp-riproducibili dichiarano la parte sostituita.
- Il proprietario rilancia lo script Entra con il redirect nuovo e ricollega i client, senza client id.
- Prova di architettura: `fastmcp` si importa solo in `adapters/inbound/mcp`, il consenso è attivo e il verificatore
  del token a monte usa `AccessTokenVerifierPort`.

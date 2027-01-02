---
paths:
  - "src/autotrading/adapters/inbound/mcp/**"
  - "tests/unit/adapters/mcp/**"
  - "tests/scenarios/E6-piattaforma-e-operativita/F6.6-server-mcp/**"
  - "specs/E6-piattaforma-e-operativita/F6.6-server-mcp/**"
---

# Adapter in ingresso: server MCP

Decisioni in `docs/adr/server-mcp-in-un-container-proprio-con-accesso-entra.md`,
`docs/adr/server-di-autorizzazione-mcp-con-il-proxy-oauth-di-fastmcp.md` (che ne sostituisce il resource server e la
libreria) e `docs/adr/stato-del-proxy-oauth-cifrato-su-un-volume.md`.

- Il sistema integrato è il Model Context Protocol: `fastmcp` si importa solo qui, con la classe server `FastMCP` e
  gli strumenti dichiarati per funzione; dalla libreria ufficiale `mcp`, su cui FastMCP poggia, vengono solo i tipi del
  protocollo, e da `key_value` l'archivio dello stato. Trasporto Streamable HTTP su `/mcp`, senza stato di sessione,
  risposte JSON; `/health` per il controllo del container. Uno strumento restituisce `CallToolResult` e dichiara lo
  schema della sua vista con `output_of`.
- Il server è server di autorizzazione per i client MCP con l'`OAuthProxy` di FastMCP davanti a Entra
  (`authorization.py`): registrazione dinamica e documento di metadati del client, PKCE, pagina di consenso sempre
  attiva; indirizzi OAuth sotto `/mcp` (`/mcp/register`, `/mcp/authorize`, `/mcp/token`, `/mcp/auth/callback`,
  `/mcp/consent`), metadati RFC 8414 su `/.well-known/oauth-authorization-server/mcp` e RFC 9728 della risorsa
  `MCP_PUBLIC_URL` che indicano il server stesso. Il login va su Entra con il client pubblico `MCP_CLIENT_ID`, il cui
  unico redirect è `https://<nome>/mcp/auth/callback` (`deploy/entra/configure-mcp-access.sh`); gli endpoint di login
  si leggono dalla discovery OIDC all'avvio.
- Il client riceve un token firmato dal server; a ogni richiesta `TenantTokenVerifier` verifica il token Entra che gli
  corrisponde con `AccessTokenVerifierPort`, la stessa porta dell'API: un token rifiutato risponde 401 con
  `WWW-Authenticate` verso i metadati; un token senza il ruolo Utente non riceve lo scope della piattaforma e risponde
  403, senza tenant creato (R0.1.1). Il tenant si risolve dall'`oid` con `ResolveTenantUseCase`.
- Lo stato del proxy (client registrati, codici, token) sta nei file di `MCP_AUTHORIZATION_DIRECTORY`, il volume
  `mcp-authorization`, cifrati con la chiave del file `MCP_AUTHORIZATION_KEY_FILE`, che firma anche i token del server;
  uno stato che la chiave non apre vale come assente (verificato in `tests/architecture/`).
- Uno strumento per ciascuna lettura e operazione sui flussi dell'API, sullo stesso caso d'uso con lo stesso comando;
  i casi d'uso arrivano in `McpUseCases`, presi da `bootstrap.mcp_use_cases` tra quelli che l'API costruisce per il
  tenant della richiesta. Nomi inglesi in snake_case, descrizione in italiano. Fra gli strumenti dei flussi ci sono
  anche quelli aggiunti dopo l'ADR, elencati in `tests/architecture/test_mcp_server.py`: `read_flow_memory` (R5.3.4),
  `read_flow_universe` e `preview_asset_universe`, la lista di oggi dell'universo automatico su un conto, chiesta
  anche prima di creare il flusso (R7.2.4, ADR universo-automatico-degli-asset-per-volume). Creazione, modifica e
  lettura del flusso portano anche orario di partenza, tipo di strategia, strategia classica coi parametri e
  chiusura parziale (ADR orario-fisso-dei-cicli-sulla-griglia-dall-epoca, ADR
  tipo-di-strategia-e-forza-relativa-deterministica, ADR chiusura-parziale-in-percentuale).
- Nessuno strumento legge, registra, ruota o cancella credenziali di conti, fonti o fornitori IA, e nessuno espone
  chiavi o segreti (verificato in `tests/architecture/`).
- Gli strumenti ricevono dataclass dell'adapter e restituiscono viste dataclass con i campi e i testi dell'API (importi
  come testi, ADR 0018; istanti ISO 8601 in UTC con `Z`). Le cartelle adapter non si importano: nessun modello di
  `adapters/inbound/api/` qui.
- Un errore del progetto diventa un risultato d'errore dello strumento con `type`, `title`, `status`, `detail` e i
  `details` dell'errore (ADR 0027); ogni altra eccezione resta il fallimento generico del server, che non ne mostra il
  testo.
- Ogni nuova operazione sui flussi dell'API va esposta anche come strumento, o dichiarata esclusa.
- Strumenti fuori dalle operazioni sui flussi, i soli nove:
  - `send_notification` (`notification_tools.py`), sul caso d'uso del messaggio di un agente, che nessuna rotta
    dell'API espone; risponde con i canali su cui la notifica è accodata (ADR
    strumento-mcp-per-la-notifica-di-un-agente);
  - `set_model_cutoff` (`trial_tools.py`), sul caso d'uso del cutoff dichiarato per un modello dell'API (R4.2.5, ADR
    cutoff-dei-modelli-per-le-prove): risponde col nome del modello sotto cui la data è salvata;
  - `create_simulated_account` (`account_tools.py`), sulla registrazione di un conto dell'API, con `name`, `exchange` e
    `virtual_balance`: il comando porta sempre credenziali vuote e nessuna scadenza, così crea conti solo su un
    exchange a saldo virtuale (ADR strumento-mcp-per-il-conto-simulato, verificato in `tests/architecture/`);
  - `set_account_margin_mode`, sulla scelta del margine del conto dell'API (ADR
    margine-isolato-o-in-comune-scelto-per-conto);
  - `read_account_total`, sul totale dei flussi di un conto dell'API (ADR
    vista-complessiva-del-conto-come-lettura-dalle-letture-registrate);
  - `read_account_state`, `list_flow_operations` e `list_sources` (`reading_tools.py`) e `close_position`
    (`position_tools.py`), sulle letture e sul comando di chiusura dell'API (ADR
    strumenti-mcp-per-conti-operazioni-fonti-e-chiusura, verificato in `tests/architecture/`): `list_sources` non
    mostra i campi di configurazione di un adapter né i loro valori, e chiama `name` ciò che l'API chiama `key`;
    `close_position` è l'unico ordine manuale, comandato dalla persona del token, con la percentuale facoltativa da 1
    a 100 (ADR chiusura-parziale-in-percentuale), e nessuno strumento apre posizioni.
    Il riferimento di pagina delle operazioni ha la forma di `application/flows/operations_cursor.py`, la stessa
    dell'API.

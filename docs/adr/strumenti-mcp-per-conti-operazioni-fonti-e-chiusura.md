# ADR strumenti-mcp-per-conti-operazioni-fonti-e-chiusura — Strumenti MCP per lo stato di un conto, le operazioni di un flusso, le fonti e la chiusura di una posizione

- Stato: proposta (9 dicembre 2026)
- Requisiti: US 794 R6.6.4 (Task 795)
- Collegate: ADR server-mcp-in-un-container-proprio-con-accesso-entra, ADR strumento-mcp-per-il-conto-simulato, ADR
  strumento-mcp-per-la-notifica-di-un-agente, ADR 0018, ADR 0023, ADR 0027, ADR 0063, ADR 0074, ADR 0080,
  `.claude/rules/tech-mcp.md`
- Verifica: prova

## Contesto e problema

R6.6.4 chiede al server MCP quattro strumenti: `read_account_state`, `list_flow_operations`, `list_sources` e
`close_position`. Ognuno ha già una rotta dell'API col suo caso d'uso (`ReadAccountStateUseCase`,
`ListFlowOperationsUseCase`, `ListSourceOffersUseCase`, `ClosePositionUseCase`), ma nessuno è in `McpUseCases`. Tre
punti chiedono una decisione: il riferimento di pagina delle operazioni oggi è codificato dentro l'adapter dell'API,
che l'adapter MCP non può importare; l'offerta di una fonte porta i campi di configurazione dei suoi adapter, alcuni
segreti, e il server MCP non parla di credenziali; la chiusura di una posizione chiede l'utente che la comanda, e gli
strumenti oggi ricevono solo i casi d'uso del tenant.

## Fattori decisionali

- `.claude/rules/tech-mcp.md`: uno strumento chiama lo stesso caso d'uso dell'API con lo stesso comando; i casi d'uso
  arrivano in `McpUseCases` da `bootstrap.mcp_use_cases`; gli strumenti ricevono dataclass dell'adapter e
  restituiscono viste dataclass con i campi e i testi dell'API (importi come testi, ADR 0018; istanti ISO 8601 in UTC
  con `Z`); nessun modello di `adapters/inbound/api/`; nessuno strumento legge, registra, ruota o cancella credenziali
  né espone chiavi o segreti, verificato in `tests/architecture/`; nomi inglesi in snake_case, descrizione in italiano.
- `CLAUDE.md`, «Nessuna duplicazione»: fra due cartelle adapter che non si importano, ciò che entrambe ripetono va nel
  livello interno che entrambe usano.
- ADR 0074 e ADR 0080: le operazioni si leggono a pagine di 50 dalla più recente, col riferimento opaco della pagina
  successiva e i totali dell'intero filtro; un riferimento non dato dalla piattaforma è `OperationsCursorInvalidError`.
- ADR 0023 e ADR 0063: l'esito di un ordine è la risposta anche quando l'exchange lo rifiuta; ciò che una chiusura
  manuale esegue entra nella storia del flusso che tratta l'asset. `ClosePositionCommand` porta l'utente che comanda.
- `access.request_identity()` dà già persona e tenant della richiesta MCP.
- La regola del server elenca come «i soli due» gli strumenti fuori dalle operazioni sui flussi. Nessuna decisione
  scritta copre questi quattro: la scelta è presa senza una regola scritta, su richiesta del proprietario (9 dicembre
  2026), con lo stesso meccanismo con cui l'elenco è già stato esteso due volte.

## Decisione

- `McpUseCases` riceve `read_account_state`, `list_flow_operations`, `list_source_offers` e `close_position`, presi
  da `bootstrap.mcp_use_cases` tra i casi d'uso del tenant della richiesta. Nessun caso d'uso nuovo.
- **Letture**, in `reading_tools.py` con l'annotazione di sola lettura esistente e viste in `reading_views.py` (o in
  un modulo di viste accanto, se quello cresce oltre una responsabilità):
  - `read_account_state(account_id: UUID)` su `ReadAccountStateCommand`: vista con `balance` e `available_margin`
    (importo e valuta), `positions` (`coin`, `side`, `size`, `leverage`, `entry_price`, `mark_price`,
    `unrealized_pnl`, `liquidation_price`) e `read_at`, gli stessi campi della risposta dell'API;
  - `list_flow_operations(flow_id: UUID, filters, after: str | None)` su `ListFlowOperationsCommand`: i filtri sono
    una dataclass dell'adapter in `reading_filters.py` con `asset`, `since`, `until`, come gli altri filtri delle
    letture; la vista ha `operations` (`occurred_at`, `flow`, `asset`, `kind`, `side`, `size`, `price`, `fee`,
    `realized_pnl`, `funding`), `next` e `totals` (`count`, `realized_pnl`, `fees`, `funding`);
  - `list_sources()` su `ListSourceOffersUseCase`: per ogni fonte `name`, `description`, `per_asset`, `parameters` e
    `adapters`; per ogni parametro `name` (il nome con cui `create_flow` e `modify_flow` lo ricevono nella mappa
    dei parametri; l'API lo chiama `key`, parola che la prova sulle credenziali del server non ammette in uno schema),
    `label`, `kind`, `default`, `minimum`, `maximum`, `choices`,
    `maximum_values`, `description`; per ogni adapter `name`, `description`, `parameters`, `offers_history`,
    `available` (vero quando non chiede configurazione o l'utente l'ha data) e `unavailable_reason`. La vista **non**
    ha i campi di configurazione dell'adapter né il loro numero.
- **Riferimento di pagina in un solo punto.** La forma testuale del riferimento (`cursor_text`, `cursor_of`, il
  separatore) esce da `adapters/inbound/api/operations.py` ed entra in un modulo di `application/flows/`, accanto ai
  casi d'uso delle operazioni, che solleva `OperationsCursorInvalidError`; l'API e il server MCP la usano entrambi. Il
  riferimento dato da uno dei due vale per l'altro.
- **Lati, tipi e importi delle operazioni in un solo punto.** Ciò che la vista delle operazioni ripeterebbe dalla
  risposta dell'API (lato di un'operazione, importo senza zeri finali) si usa dal livello interno se già ci sta; se
  sta solo nell'adapter dell'API si sposta nel livello interno nello stesso lavoro, mai copiato.
- **Chiusura**, in un modulo nuovo `position_tools.py` installato dal server come gli altri gruppi:
  `close_position(account_id: UUID, coin: str)` costruisce `ClosePositionCommand(account_id, coin, user_id)` con
  l'utente di `request_identity()`, che il server passa all'installazione del gruppo come funzione, e risponde con
  la vista dell'esito dell'ordine (`order_id`, `status`, `coin`, `filled_size`, `average_price`, `fee`,
  `realized_pnl`, `executed_at`, `reason`, `exchange_message`). Annotazioni: non di sola lettura, distruttivo, non
  idempotente. Nessuno strumento di apertura.
- Gli errori del progetto (404 conto o flusso non trovato, 409 nessuna posizione aperta sull'asset, 422 riferimento di
  pagina non valido) passano da
  `problem_of` come ogni altro.
- Prove di architettura in `tests/architecture/test_mcp_server.py`, che citano questa ADR: l'insieme degli strumenti
  del server comprende i quattro nuovi; lo schema d'uscita di `list_sources` non ha proprietà dei campi di
  configurazione; le prove esistenti sull'assenza di strumenti e casi d'uso che nominano credenziali restano verdi
  senza allentarle.
- `.claude/rules/tech-mcp.md` elenca i quattro strumenti tra quelli fuori dalle operazioni sui flussi, con le due
  regole proprie: `list_sources` non mostra i campi di configurazione, `close_position` è l'unico ordine manuale. Le
  istruzioni del server (`INSTRUCTIONS`) nominano conti, operazioni e fonti.

## Alternative scartate

- **Copiare nell'adapter MCP la codifica del riferimento di pagina**: nessun file dell'API toccato, ma la stessa
  conoscenza in due adapter, contro la regola sulla duplicazione, e due forme che possono divergere.
- **Mostrare i campi di configurazione delle fonti senza i valori**: utile a sapere che cosa manca, ma porta nello
  schema degli strumenti nomi di chiavi e il segno «segreto», contro la regola del server; il motivo testuale
  dell'adapter non attivabile dice già che cosa manca.
- **Chiusura per flusso (`flow_id` e asset) invece che per conto**: più vicina al linguaggio dei flussi, ma chiede un
  caso d'uso nuovo; la dashboard chiude per conto e asset e il requisito chiede le stesse regole.
- **Operazioni del conto ed esportazione CSV**: fuori dal requisito.

## Conseguenze

- Un agente legge il valore vero di un conto, misura commissioni e slittamento dalle esecuzioni, sceglie fonti e
  parametri dal catalogo vivo e chiude una posizione senza la dashboard.
- Il server MCP comanda per la prima volta un ordine a mano: vale per ogni conto dell'utente, anche non simulato, come
  il comando della dashboard. È una chiusura, quindi riduce l'esposizione; l'apertura manuale resta rifiutata ovunque.
- La forma del riferimento di pagina delle operazioni diventa parte del livello application.

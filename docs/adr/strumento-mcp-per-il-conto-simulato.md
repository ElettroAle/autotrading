# ADR strumento-mcp-per-il-conto-simulato — Strumento MCP per creare un conto simulato

- Stato: proposta (9 dicembre 2026)
- Requisiti: US 791 R6.6.3 (Task 792)
- Collegate: ADR server-mcp-in-un-container-proprio-con-accesso-entra, ADR
  strumento-mcp-per-la-notifica-di-un-agente, ADR exchange-simulato-con-porte-di-lettura-e-scrittura, ADR 0027,
  `.claude/rules/tech-mcp.md`, `.claude/rules/context-accounts.md`
- Verifica: prova

## Contesto e problema

R6.6.3 chiede al server MCP lo strumento `create_simulated_account` con `name`, `exchange` e `virtual_balance`: crea
un conto nel tenant di chi chiama su un exchange che tiene un saldo virtuale (R6.3.2), con le regole della
registrazione dalla dashboard, e non tocca credenziali. Il server MCP oggi non ha casi d'uso che scrivono conti, e la
sua regola vieta ogni strumento che legge, registra, ruota o cancella credenziali. Serve decidere su quale caso d'uso
si appoggia lo strumento e che cosa garantisce che non diventi una via per registrare credenziali.

## Fattori decisionali

- `.claude/rules/tech-mcp.md`: uno strumento chiama lo stesso caso d'uso dell'API con lo stesso comando; i casi d'uso
  arrivano in `McpUseCases`, presi da `bootstrap.mcp_use_cases` tra quelli del tenant della richiesta; gli strumenti
  ricevono dataclass dell'adapter e restituiscono viste dataclass con i testi dell'API (importi come testi, ADR 0018);
  nomi inglesi in snake_case, descrizione in italiano; un errore del progetto diventa un risultato d'errore (ADR 0027);
  nessuno strumento legge, registra, ruota o cancella credenziali, verificato in `tests/architecture/`.
- ADR server-mcp-in-un-container-proprio-con-accesso-entra: il 401 e il 403 del token li dà `TenantTokenVerifier`.
- ADR exchange-simulato-con-porte-di-lettura-e-scrittura e `RegisterAccountUseCase`: un exchange che non dichiara
  campi di credenziali non ne sigilla; uno che tiene un saldo virtuale apre il conto sul saldo dato; un saldo virtuale
  dato a un exchange che non ne tiene è `VirtualBalanceNotHeldError` (409).
- `CLAUDE.md`, «Nessuna duplicazione» e «Domain e application non nominano tecnologie, exchange»: la sequenza della
  registrazione vive in un solo caso d'uso, e nessun livello interno nomina l'exchange simulato.
- Nessuna decisione scritta copre uno strumento MCP che scrive conti: la scelta qui sotto è presa senza una regola
  scritta, su richiesta del proprietario (9 dicembre 2026).

## Decisione

- `McpUseCases` riceve `register_account: RegisterAccountUseCase`, preso da `bootstrap.mcp_use_cases` tra i casi d'uso
  del tenant della richiesta. Nessun caso d'uso nuovo: la registrazione resta una sola.
- Un modulo nuovo dell'adapter, `account_tools.py`, installato dal server come gli altri gruppi di strumenti, dichiara
  lo strumento `create_simulated_account(name: str, exchange: str, virtual_balance: Decimal)`:
  - descrizione in italiano: crea un conto simulato dell'utente su un exchange a saldo virtuale, col saldo di partenza
    dato; il nome dell'exchange è quello che mostra `list_accounts`;
  - annotazioni: non di sola lettura, non distruttivo, non idempotente;
  - costruisce sempre `RegisterAccountCommand(name, exchange, {}, None, virtual_balance)`: la mappa delle credenziali
    è vuota e la scadenza assente per costruzione, e il saldo virtuale è obbligatorio nello schema dello strumento;
  - risponde con `answer_of` e la vista `SimulatedAccountView(id, name, exchange, balance, currency)` in
    `account_views.py`, col saldo come testo.
- `RegisterAccountUseCase.execute` rifiuta un saldo virtuale dato a un exchange che non ne tiene **prima** di guardare
  le credenziali: così lo strumento, che dà sempre il saldo e mai credenziali, su un exchange che muove fondi risponde
  `VirtualBalanceNotHeldError` e non l'errore di un campo di credenziali mancante. Per la dashboard l'esito non
  cambia: la stessa richiesta era già rifiutata.
- Gli errori del progetto (422 nome o saldo, 409 nome in uso o exchange senza saldo virtuale, 422 exchange non
  supportato) passano da `problem_of` come ogni altro.
- Prova di architettura in `tests/architecture/test_mcp_server.py`, che cita questa ADR: l'insieme degli strumenti del
  server è quello dell'ADR del server più lo strumento di notifica più `create_simulated_account`; lo schema di
  ingresso di `create_simulated_account` ha le sole proprietà `name`, `exchange` e `virtual_balance`; il modulo
  `account_tools.py` costruisce il comando con una mappa di credenziali vuota e senza scadenza. Le prove esistenti
  sull'assenza di strumenti e di casi d'uso che nominano credenziali restano verdi senza modifiche.
- `.claude/rules/tech-mcp.md` nomina `create_simulated_account` accanto a `send_notification` tra gli strumenti fuori
  dalle operazioni sui flussi, con la regola che il comando porta sempre credenziali vuote.

## Alternative scartate

- **Caso d'uso nuovo dedicato al conto simulato**: confine più stretto nel tipo, ma ripete la sequenza della
  registrazione (nome libero, apertura del saldo, lettura dello stato, salvataggio) contro la regola sulla
  duplicazione.
- **Strumento generico `register_account` con le credenziali**: contraddice la regola del server MCP sulle
  credenziali.
- **Strumento senza il parametro `exchange`, con l'exchange simulato scelto dall'adapter**: l'adapter MCP nominerebbe
  un exchange che conosce solo la composizione, e smetterebbe di valere con un secondo exchange a saldo virtuale.

## Conseguenze

- Un agente con l'accesso MCP dell'utente crea da solo i conti simulati che gli servono; i conti con credenziali
  restano registrabili solo dalla dashboard.
- `McpUseCases` contiene un caso d'uso che, chiamato con altre credenziali, le sigillerebbe: la garanzia sta nello
  strumento, che non le riceve, ed è difesa dalla prova di architettura.

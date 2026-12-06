# ADR strumento-mcp-per-la-notifica-di-un-agente — Strumento MCP per la notifica di un agente

- Stato: proposta (6 dicembre 2026)
- Requisiti: US 787 R6.6.2 (Task 789)
- Collegate: ADR server-mcp-in-un-container-proprio-con-accesso-entra, ADR
  messaggio-di-un-agente-come-tipo-di-evento-del-conto, ADR 0027, `.claude/rules/tech-mcp.md`,
  `.claude/rules/context-notifications.md`
- Verifica: prova

## Contesto e problema

R6.6.2 chiede al server MCP lo strumento `send_notification` con `title` e `text`. Chi chiama è l'utente autenticato
dal token dell'accesso MCP e la notifica va solo al suo tenant. La risposta elenca i canali su cui il messaggio è
accodato, un errore del progetto torna come risultato d'errore, e un token senza il ruolo Utente è rifiutato con 403.
Serve decidere come lo strumento si aggancia al caso d'uso.

## Fattori decisionali

- `.claude/rules/tech-mcp.md`: gli strumenti ricevono dataclass dell'adapter e restituiscono viste dataclass; i casi
  d'uso arrivano in `McpUseCases`, presi da `bootstrap.mcp_use_cases` tra quelli che l'API costruisce per il tenant
  della richiesta; nomi inglesi in snake_case e descrizione in italiano; un errore del progetto diventa un risultato
  d'errore con i `details` (ADR 0027). Il 401 e il 403 del token li dà già `TenantTokenVerifier`.
- ADR messaggio-di-un-agente-come-tipo-di-evento-del-conto: `SendAgentMessageUseCase` con
  `SendAgentMessageCommand(title, text)` restituisce i canali.
- R6.6.2: nessuna operazione equivalente nell'API della dashboard.

## Decisione

- `McpUseCases` riceve `send_agent_message: SendAgentMessageUseCase`, preso da `bootstrap.mcp_use_cases` tra i casi
  d'uso del tenant della richiesta.
- Un modulo nuovo dell'adapter, `notification_tools.py`, installato dal server come gli altri gruppi di strumenti,
  dichiara lo strumento `send_notification(title: str, text: str)`:
  - descrizione in italiano: manda all'utente una notifica sui canali che ha scelto per i messaggi di un agente;
  - annotazioni: non di sola lettura, non distruttivo, non idempotente;
  - chiama il caso d'uso con il comando e risponde con `answer_of`.
- La vista `NotificationSentView(channels: list[str])` porta i canali con i nomi del domain (`chat`, `email`), nell'ordine
  dei canali; senza canali la lista è vuota e la descrizione dello strumento dice che la notifica resta nella
  campanella.
- Gli errori 400 (campo e limiti nei `details`) e 429 (massimo orario nei `details`) passano da `problem_of` come ogni
  errore del progetto.
- `.claude/rules/tech-mcp.md` nomina lo strumento di notifica come unico strumento fuori dalle operazioni sui flussi.
  `.claude/rules/context-notifications.md` aggiunge al glossario il messaggio di un agente e la regola del massimo
  orario.

## Alternative scartate

- **Strumento nel modulo delle operazioni sui flussi**: la notifica non è un'operazione su un flusso.
- **Rotta dell'API e strumento sopra la rotta**: fuori perimetro, e lo strumento chiama il caso d'uso come gli altri.

## Conseguenze

- Gli agenti con l'accesso MCP dell'utente possono avvisarlo senza bot né token fuori dalla piattaforma, entro il
  massimo orario dell'installazione.

# ADR messaggio-di-un-agente-come-tipo-di-evento-del-conto — Messaggio di un agente come tipo di evento del conto

- Stato: proposta (6 dicembre 2026)
- Requisiti: US 787 R6.6.2 (Task 788)
- Collegate: ADR notifica-strutturata-con-icona-titolo-e-valori, ADR resa-della-notifica-per-telegram-ed-email,
  ADR canali-delle-notifiche-per-tipo-di-evento, ADR canali-delle-notifiche-come-insieme, ADR
  notifiche-nell-app-salvate-per-tenant, ADR 0134 (notifica di prova Telegram anche dall'API), ADR 0027,
  `.claude/rules/context-notifications.md`
- Verifica: prova

## Contesto e problema

R6.6.2 chiede che un agente esterno mandi all'utente una notifica con titolo e testo. La notifica deve essere un tipo di
evento nuovo, «messaggio di un agente», del conto e non di un flusso, e seguire la strada delle altre notifiche:
campanella sempre, poi i canali scelti per il tipo di evento, con consegna dalla coda di uscita. Sono richiesti anche
i limiti su titolo e testo, un massimo di messaggi per tenant in un'ora mobile, testo semplice e la risposta con i
canali su cui il messaggio è stato accodato. Serve decidere dove vivono il tipo, le regole e il conteggio, e come il
caso d'uso conosce i canali senza ripetere la logica di `NotifyUseCase`.

## Fattori decisionali

- R6.6.2: titolo da 1 a 100 caratteri, testo da 1 a 3000; massimo orario come impostazione dell'installazione,
  predefinito 10; oltre il limite un errore tipizzato 429 e nulla accodato; testo semplice; risposta con i canali.
- `CLAUDE.md`: le regole sui valori nel domain; un caso d'uso per modulo; l'errore dichiara la propria risposta (ADR
  0027); nessuna duplicazione; configurazione per adapter con impostazioni facoltative e default nel domain.
- ADR resa-della-notifica-per-telegram-ed-email: nell'outbox viaggia il testo semplice preparato dal domain, Telegram
  senza `parse_mode` ed email `text/plain`. Il testo dell'agente quindi non viene interpretato da nessun canale.
- ADR 0134: nell'API la notifica passa da `NotifierPort`, realizzata dall'adapter del worker; il worker salva nella
  campanella e accoda con `NotifyUseCase`.
- ADR canali-delle-notifiche-come-insieme: `NotificationChannel.missing_links` dice già, nel domain, che cosa manca a
  un canale per raggiungere il tenant.

## Decisione

- **Domain, tipo di evento.** `NotificationEvent.AGENT_MESSAGE = "messaggio di un agente"`, tra gli eventi del conto
  (`of_flow` falso), con un'icona propria (robot, `\U0001f916`). Senza flusso non ha eccezioni per flusso, come gli
  altri eventi del conto.
- **Domain, messaggio.** Un value object `AgentMessage` (titolo, testo) valida i limiti e solleva errori tipizzati
  400. Ogni errore nomina nei `details` il campo (`title` o `text`) e i suoi limiti (`minimum`, `maximum`). Un titolo
  o un testo di soli spazi vale come vuoto. `Notification.agent_message(message)` costruisce la notifica:
  - soggetto `Messaggio di un agente` e headline il titolo dell'agente, quindi il titolo della notifica è
    `🤖 Messaggio di un agente: <titolo>`;
  - corpo con il testo dell'agente alla lettera, come riga libera. `NotificationLine` riceve la forma libera senza
    etichetta: una riga senza etichetta si scrive come il solo valore;
  - nessuna destinazione nella dashboard.
- **Domain, massimo orario.** `AgentMessageLimit` (intero da 1 in su, `DEFAULT = 10`) con il suo errore tipizzato.
  L'ora mobile è di 60 minuti: contano i messaggi di un agente nella campanella del tenant con istante successivo a
  «adesso meno 60 minuti».
- **Campanella.** `NotificationInboxPort` riceve `count_since(event, since) -> int`. La tabella `inbox_notifications`
  riceve una colonna facoltativa `event` (migrazione Alembic; le righe esistenti restano senza valore), scritta da
  `add` con il tipo della notifica. La lettura della campanella non cambia.
- **Caso d'uso** `SendAgentMessageUseCase` nel contesto `notifications`, con il comando
  `SendAgentMessageCommand(title, text)`:
  1. costruisce `AgentMessage`, quindi i limiti di titolo e testo valgono prima di tutto (errore 400);
  2. conta i messaggi di un agente dell'ultima ora con `count_since` e l'orologio. Al massimo raggiunto solleva
     `AgentMessagesHourlyLimitReachedError` (application, `status_code` 429, `details` con `maximum`) e non notifica
     nulla;
  3. calcola i canali che il messaggio raggiunge: i canali scelti per il tipo di evento (`ChannelPreferences`) per cui
     `missing_links` è vuoto, letti dalle porte già legate al tenant (chat collegata, indirizzo delle notifiche, server
     di posta), nell'ordine dei canali. La regola resta nel domain, quindi nessuna copia di `NotifyUseCase`;
  4. consegna la notifica con `NotifierPort`, come ogni notifica dell'API;
  5. restituisce un risultato con i canali, vuoto senza canali.
- **Impostazione.** Il massimo orario è l'impostazione facoltativa dell'installazione `AGENT_MESSAGES_PER_HOUR`, letta
  e validata (intero, poi `AgentMessageLimit`) da `adapters/inbound/api/configuration.py`, che compone i casi d'uso
  del tenant usati dall'API e dal server MCP. Senza valore vale `AgentMessageLimit.DEFAULT`. Il compose delle
  installazioni non la imposta.
- **Esposizione.** Il caso d'uso entra nei casi d'uso del tenant (`TenantUseCases`) e lo usa solo il server MCP: nessuna
  rotta dell'API (fuori perimetro).
- **Dashboard.** Il tipo di evento compare tra i canali delle notifiche con la sua etichetta e il suo testo informativo
  (`setting-info.ts`), senza eccezione per flusso, come gli altri eventi del conto.

## Alternative scartate

- **Tabella propria dei messaggi di un agente per il conteggio**: duplica ciò che la campanella già conserva per ogni
  notifica.
- **`NotifyUseCase` che restituisce i canali accodati**: nell'API la notifica passa dal worker con `NotifierPort`, che
  non restituisce nulla. Cambiare il contratto della porta e il protocollo verso il worker per una sola risposta non
  vale la complessità, quando la regola dei canali raggiungibili è già nel domain.
- **Limite di frequenza nel server MCP**: è una regola del messaggio di un agente, non della tecnologia MCP. Nel caso
  d'uso vale per ogni ingresso.

## Conseguenze

- Una consegna al worker che fallisce si registra come per ogni notifica dell'API (ADR 0134). La risposta dice i canali
  su cui il messaggio va accodato secondo scelte e collegamenti del tenant.
- I messaggi di un agente salvati prima della colonna `event` non esistono: il conteggio parte con la migrazione.

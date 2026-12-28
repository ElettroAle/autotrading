---
paths:
  - "src/autotrading/*/notifications/**"
  - "tests/**/notifications/**"
  - "specs/E1-flussi-autonomi/F1.8-notifiche/**"
---

# Contesto notifications

Le notifiche all'utente su Telegram e via email (R3.5.2), sui canali scelti per tipo di evento (R3.5.3), e nella
campanella della dashboard (R6.2.1); gli avvisi (R6.2.3).

## Glossario

- **Linked chat**: chat Telegram collegata a un tenant; al massimo una per tenant, un nuovo collegamento
  sostituisce il precedente (R1.8.1).
- **Link code**: codice monouso valido 15 minuti, inviato dall'utente al bot dalla propria chat.
- **Notification**: evento del flusso o del conto con i valori essenziali; i tipi di evento sono in
  `NotificationEvent`: apertura, chiusura, stop loss e take profit attivati, liquidazione, ciclo fallito, ordine
  rifiutato, pausa automatica, perdita massima raggiunta, decisione ridotta o bloccata dal rischio, posizione ed
  esecuzione non attribuibili, allarme di riconciliazione, incasso, chiusura di emergenza, scadenza di una chiave,
  credenziali di una fonte rifiutate, messaggio di un agente (R1.8.2, R3.5.1, ADR
  eventi-notificabili-di-rischio-e-capitale).
- **Inbox notification** (campanella): ogni notifica generata per il tenant, qualunque siano i suoi canali, letta o
  no, conservata 90 giorni con icona, flusso o conto, valori e link (R6.2.1, ADR notifiche-nell-app-salvate-per-tenant).
- **Alert** (avviso): ciò che chiede un intervento, con gravità, stato e risorsa interessata (R6.2.3, ADR
  avvisi-nel-contesto-delle-notifiche).
- **Messaggio di un agente**: notifica con titolo e testo semplice che un agente esterno manda all'utente dal server
  MCP; tipo di evento del conto, con icona propria e intestazione «Messaggio di un agente» (R6.6.2).

## Regole

- Un solo bot della piattaforma, in long polling: nessuna porta in ingresso. Il token del bot è un file
  montato in sola lettura, mai una variabile d'ambiente.
- Una notifica va solo ai canali del tenant (la chat collegata e l'indirizzo email delle notifiche) compresi
  nell'insieme di canali scelto per il suo tipo di evento, o nell'eccezione del suo flusso, e disponibili; non
  contiene mai credenziali (ADR canale-email-delle-notifiche-con-smtp, ADR canali-delle-notifiche-per-tipo-di-evento,
  ADR canali-delle-notifiche-come-insieme). La campanella la riceve sempre.
- Un invio che fallisce si registra e non fa fallire il ciclo. Senza un canale collegato e scelto non si invia nulla;
  l'email parte solo dal server di posta che il tenant ha indicato nella dashboard (ADR server-di-posta-per-tenant), con
  la password aperta solo dal worker.
- La risposta a un codice scaduto, già usato o inesistente è la stessa e non rivela se il codice è esistito.
- Il codice si salva solo come digest; il bot trova il tenant dal digest e riscatta il codice con le porte
  legate a quel tenant. Il bot gira nel worker; senza token le notifiche sono disattivate, mai un errore
  di avvio (ADR 0035).
- Il codice si legge da solo o dopo il comando di avvio; un messaggio senza codice, o un altro comando,
  riceve le istruzioni per il collegamento, mai "codice non valido" (Bug 163).
- Il comando `/prova` (anche `/prova@<bot>`) dalla chat collegata invia una notifica di prova con il
  `NotifyUseCase` di ogni tenant collegato alla chat; da una chat non collegata riceve le istruzioni. Il bot
  trova i tenant dalla chat con `LinkedChatLookupPort`, unica lettura delle chat prima del tenant (ADR 0081).
- Il codice arriva con il link `t.me/<bot>?start=<codice>`; il nome del bot si chiede a Telegram (`getMe`)
  nel worker, l'API lo chiede al worker; senza bot attivo il link è assente e il codice vale lo stesso
  (ADR 0072).
- Un messaggio di un agente ha titolo da 1 a 100 caratteri e testo da 1 a 3000, regole del domain (`AgentMessage`);
  un tenant ne riceve al massimo `AGENT_MESSAGES_PER_HOUR` (predefinito 10) in un'ora mobile, contati nella
  campanella: oltre il massimo il caso d'uso risponde 429 e non notifica nulla (ADR
  messaggio-di-un-agente-come-tipo-di-evento-del-conto).

## Porte del contesto

Repository delle chat collegate e dei codici, ricerca dei tenant di una chat (`LinkedChatLookupPort`), invio dei
messaggi (`MessengerPort`, `MailerPort`) attraverso l'outbox (`OutboxPort`), ricezione dei messaggi al bot, link di
avvio del bot (`BotStartLinkPort`), indirizzo email e server di posta del tenant con la password cifrata, preferenze
dei canali, notifiche della campanella (`NotificationInboxPort`), avvisi (`AlertRepositoryPort`), chiavi in scadenza
e loro avvisi giornalieri.

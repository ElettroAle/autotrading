# language: it
@R6.6.2
Funzionalità: R6.6.2 Notifica all'utente da un agente via MCP
  Come utente che fa lavorare un agente esterno sulla piattaforma attraverso il server MCP
  Voglio che l'agente possa mandarmi una notifica con un titolo e un testo
  Perché ricevo l'esito del suo lavoro sui canali che ho già collegato, senza bot né token fuori dalla piattaforma

  Lo studio autonomo dei flussi gira senza interfaccia e la piattaforma si usa solo attraverso il server MCP: un agente
  manda all'utente un messaggio con lo strumento "send_notification", con titolo e testo. Chi chiama è l'utente
  autenticato dall'accesso MCP e la notifica va solo al suo tenant. «Messaggio di un agente» è un tipo di evento del
  conto, non di un flusso: va sempre nella campanella della dashboard, poi sui canali scelti dall'utente per quel tipo
  di evento, predefiniti come per gli altri eventi, con i tentativi della coda di uscita. Ogni canale lo riconosce
  dall'icona propria e dall'intestazione «Messaggio di un agente» prima del titolo. Titolo da 1 a 100 caratteri, testo
  da 1 a 3000; al massimo 10 messaggi di un agente per tenant in un'ora mobile, un'impostazione dell'installazione
  (predefinito 10): oltre il limite lo strumento risponde con un errore e non accoda nulla. Il testo è testo semplice,
  senza formattazione interpretata dal canale né collegamenti aggiunti. Lo strumento risponde con i canali su cui il
  messaggio è stato accodato; senza canali la notifica resta nella campanella e la risposta lo dice.

  Fuori ambito: l'avviso di un'esecuzione dell'agente che non è partita (accesso scaduto), e un'operazione equivalente
  nell'API della dashboard.

  Contesto:
    Dato che l'utente "anna" ha il ruolo Utente e una chat collegata
    E che "anna" non ha cambiato i canali del tipo di evento "messaggio di un agente"

  Scenario: Un agente manda una notifica
    Quando un agente con l'accesso MCP di "anna" chiama "send_notification" con titolo "Controllo del 6 dicembre" e testo "Nessuna soglia superata"
    Allora la campanella di "anna" contiene una notifica del tipo "messaggio di un agente" con quel titolo e quel testo
    E un messaggio per la chat di "anna" è nella coda di uscita
    E il messaggio comincia con l'intestazione "Messaggio di un agente"
    E lo strumento risponde con i canali "chat"

  Scenario: La notifica va solo al tenant di chi chiama
    Dato che l'utente "bruno" ha una chat collegata
    Quando un agente con l'accesso MCP di "anna" chiama "send_notification"
    Allora nessun messaggio per "bruno" è nella coda di uscita
    E la campanella di "bruno" non cambia

  Scenario: I canali sono quelli scelti per il tipo di evento
    Dato che "anna" ha scelto il solo canale "email" per il tipo di evento "messaggio di un agente"
    E che "anna" ha un indirizzo delle notifiche e un server di posta
    Quando un agente con l'accesso MCP di "anna" chiama "send_notification"
    Allora un messaggio per l'indirizzo di "anna" è nella coda di uscita
    E nessun messaggio per la chat di "anna" è nella coda di uscita

  Scenario: Senza canali la notifica resta nella campanella
    Dato che "anna" ha scelto nessun canale per il tipo di evento "messaggio di un agente"
    Quando un agente con l'accesso MCP di "anna" chiama "send_notification"
    Allora la campanella di "anna" contiene la notifica
    E lo strumento risponde con nessun canale

  Schema dello scenario: Titolo o testo fuori dai limiti
    Quando un agente con l'accesso MCP di "anna" chiama "send_notification" con titolo di <titolo> caratteri e testo di <testo> caratteri
    Allora lo strumento risponde con un errore 400 che nomina il campo "<campo>" e i suoi limiti
    E la campanella di "anna" non cambia

    Esempi:
      | titolo | testo | campo |
      | 0      | 10    | title |
      | 101    | 10    | title |
      | 10     | 0     | text  |
      | 10     | 3001  | text  |

  Scenario: Limite orario superato
    Dato che il massimo orario dei messaggi di un agente è 10
    E che nell'ultima ora "anna" ha ricevuto 10 messaggi di un agente
    Quando un agente con l'accesso MCP di "anna" chiama "send_notification"
    Allora lo strumento risponde con un errore 429 che dice il massimo orario
    E la campanella di "anna" non cambia
    E nessun messaggio è accodato

  Scenario: Il limite orario è una finestra mobile
    Dato che il massimo orario dei messaggi di un agente è 10
    E che "anna" ha ricevuto 10 messaggi di un agente, il più vecchio 61 minuti fa
    Quando un agente con l'accesso MCP di "anna" chiama "send_notification"
    Allora la notifica è accettata

  Scenario: Il testo non è interpretato
    Quando un agente con l'accesso MCP di "anna" chiama "send_notification" con testo "<b>grassetto</b> [link](http://esempio)"
    Allora il messaggio per la chat di "anna" contiene quel testo alla lettera

  Scenario: Token senza il ruolo Utente
    Quando un agente con un token senza il ruolo Utente chiama "send_notification"
    Allora la chiamata è rifiutata con 403
    E nessuna notifica è creata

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

  Scenario: Il tipo di evento compare tra i canali delle notifiche
    Quando "anna" apre i canali delle notifiche
    Allora vede il tipo di evento "messaggio di un agente" con i suoi canali
    E non può dargli un'eccezione per flusso

# language: it
@R6.6.5 @pipeline
Funzionalità: R6.6.5 Piattaforma raggiungibile da internet
  Come utente della piattaforma
  Voglio usare dashboard, API e server MCP anche da un dispositivo o da un client che non sta nella rete privata dell'installazione
  Perché gestisco i miei flussi da qualunque rete e gli agenti che girano nel cloud, come i connettori di claude.ai, li usano senza l'app della rete privata

  Dashboard, API e server MCP si raggiungono da internet agli indirizzi di oggi, con lo stesso accesso Entra: senza un accesso valido con il ruolo Utente ogni richiesta ai dati è rifiutata. L'accesso amministrativo alla macchina resta solo dalla rete privata, e la macchina continua a non accettare connessioni dirette da Internet.

  Fuori ambito: dominio personalizzato, limite di frequenza delle richieste, registrazione del client dei connettori di claude.ai.

  Scenario: Client MCP fuori dalla rete privata con l'accesso dell'utente
    Dato che "anna" ha il ruolo Utente e il flusso "alfa" nell'installazione "dev"
    Quando un client MCP fuori dalla rete privata si collega all'installazione "dev" con l'accesso Entra di "anna"
    Allora il client riceve l'elenco dei flussi di "anna" con "alfa"

  Scenario: Client MCP fuori dalla rete privata senza accesso
    Quando un client MCP fuori dalla rete privata chiede l'elenco dei flussi all'installazione "dev" senza accesso
    Allora la richiesta è rifiutata come non autenticata

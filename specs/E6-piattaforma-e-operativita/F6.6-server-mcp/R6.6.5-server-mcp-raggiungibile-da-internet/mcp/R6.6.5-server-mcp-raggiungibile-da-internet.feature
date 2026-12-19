# language: it
@R6.6.5 @pipeline
Funzionalità: R6.6.5 Server MCP raggiungibile da internet
  Come utente che usa la piattaforma da un client IA
  Voglio raggiungere il server MCP anche da un client che non sta nella rete privata dell'installazione
  Perché gli agenti che girano nel cloud, come i connettori di claude.ai, gestiscano i miei flussi senza l'app della rete privata

  Da internet si raggiunge solo il server MCP, con lo stesso accesso Entra di oggi: senza un accesso valido con il ruolo Utente ogni richiesta è rifiutata. API e dashboard restano raggiungibili solo dalla rete privata, e la macchina continua a non accettare connessioni dirette da Internet.

  Fuori ambito: API e dashboard da internet, dominio personalizzato, registrazione del client dei connettori di claude.ai.

  Scenario: Client fuori dalla rete privata con l'accesso dell'utente
    Dato che "anna" ha il ruolo Utente e il flusso "alfa" nell'installazione "dev"
    Quando un client MCP fuori dalla rete privata si collega all'installazione "dev" con l'accesso Entra di "anna"
    Allora il client riceve l'elenco dei flussi di "anna" con "alfa"

  Scenario: Client fuori dalla rete privata senza accesso
    Quando un client MCP fuori dalla rete privata chiede l'elenco dei flussi all'installazione "dev" senza accesso
    Allora la richiesta è rifiutata come non autenticata

  Scenario: API e dashboard restano nella rete privata
    Quando un browser fuori dalla rete privata apre la dashboard dell'installazione "dev"
    Allora la connessione non riesce

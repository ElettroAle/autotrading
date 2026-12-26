# language: it
@R6.6.6
Funzionalità: R6.6.6 Collegamento di qualunque client MCP
  Come utente
  Voglio collegare al server MCP qualunque client IA con il solo indirizzo e il mio accesso Entra
  Perché non devo far registrare ogni client prima di usarlo

  Il server MCP fa da server di autorizzazione per i client: il client si registra da solo (registrazione dinamica o
  documento di metadati del client), l'utente entra con Entra come oggi e autorizza il client, il client riceve un token
  del server MCP. Ruolo Utente e tenant restano quelli di Entra.

  Contesto:
    Dato che "anna" ha il flusso "alfa"

  Scenario: Client mai visto che si registra da solo
    Dato un client MCP mai collegato che conosce solo l'indirizzo del server
    Quando si registra da solo e "anna" entra con Entra e lo autorizza
    Allora il client riceve l'elenco dei flussi con "alfa"

  Scenario: Client riconosciuto dal suo documento di metadati
    Dato un client MCP che si presenta con l'indirizzo del proprio documento di metadati
    Quando "anna" entra con Entra e lo autorizza
    Allora il client riceve l'elenco dei flussi con "alfa"

  Scenario: Autorizzazione negata
    Quando "anna" entra con Entra ma non autorizza il client
    Allora il client non riceve alcun token

  Scenario: Persona senza il ruolo Utente
    Quando una persona senza il ruolo Utente entra con Entra e autorizza il client
    Allora il client è rifiutato come non autorizzato e nessun tenant viene creato

  Scenario: Token non valido
    Quando un client chiede l'elenco dei flussi con un token scaduto o alterato
    Allora la richiesta è rifiutata come non autenticata e il client è rimandato al login

  @pipeline
  Scenario: Collegamento a dev da internet
    Quando un client MCP si registra da solo all'indirizzo pubblico di dev
    Allora riceve il proprio identificativo e l'indirizzo di login

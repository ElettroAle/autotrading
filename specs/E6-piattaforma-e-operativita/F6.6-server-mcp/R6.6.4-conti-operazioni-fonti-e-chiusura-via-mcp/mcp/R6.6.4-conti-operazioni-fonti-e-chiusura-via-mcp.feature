# language: it
@R6.6.4
Funzionalità: R6.6.4 Stato dei conti, operazioni, fonti e chiusura di una posizione via MCP
  Come utente che fa lavorare un agente esterno sulla piattaforma attraverso il server MCP
  Voglio che l'agente legga lo stato di un conto, le operazioni di un flusso e le fonti disponibili, e chiuda una posizione
  Perché gli faccio misurare e governare i flussi senza che io debba leggere o agire dalla dashboard al suo posto

  Lo studio autonomo dei flussi usa la piattaforma solo attraverso il server MCP. Quattro strumenti: chi chiama è
  l'utente autenticato dal token dell'accesso MCP e ogni strumento vede e tocca solo il suo tenant, con le stesse
  regole, gli stessi dati e gli stessi errori della lettura o dell'operazione corrispondente usata dalla dashboard.
  "read_account_state" dà lo stato del conto letto ora dall'exchange: saldo, margine disponibile, posizioni aperte e
  istante della lettura (R0.2.2). "list_flow_operations" dà esecuzioni e pagamenti di funding del flusso dalla più
  recente, al più 50 per pagina, col riferimento della pagina successiva e i totali dell'intero filtro, con i filtri
  facoltativi per asset e periodo. "list_sources" dà le fonti che un flusso può avere, ciascuna con descrizione,
  parametri e adapter, e per ogni adapter se offre lo storico, se è attivabile per l'utente e, quando non lo è, il
  motivo (R4.1.1, R4.1.2); non elenca i campi di configurazione di un adapter e non ne mostra i valori.
  "close_position" chiude a mercato la posizione dell'asset sul conto, tutta o la percentuale indicata da 1 a 100
  (R5.4.1), come il comando di chiusura dell'API (R0.3.2): l'esito dell'ordine è la risposta e dice se la posizione è
  chiusa tutta; ciò che è eseguito entra nelle operazioni del flusso che tratta l'asset e, se la posizione è chiusa
  tutta, nel suo storico delle posizioni chiuse.
  Nessuno strumento apre posizioni a mano, e nessuno dei quattro riceve, legge o restituisce credenziali, chiavi o
  segreti (R6.6.1).

  Fuori ambito: operazioni di un conto fuori dai flussi, esportazione CSV, prova di una fonte, configurazione delle
  fonti, chiusura di emergenza di più flussi, apertura manuale.

  Contesto:
    Dato che l'utente "anna" ha il ruolo Utente
    E che "anna" ha il conto simulato "Simulato studio 1" con saldo virtuale "8000"
    E che "anna" ha il flusso "Studio 9" sul conto "Simulato studio 1"

  Scenario: Stato di un conto
    Dato che il conto "Simulato studio 1" ha una posizione long aperta su "BTC"
    Quando un agente con l'accesso MCP di "anna" chiama "read_account_state" sul conto "Simulato studio 1"
    Allora lo strumento risponde con saldo, margine disponibile e istante della lettura
    E le posizioni contengono "BTC" con lato, dimensione, leva, prezzo d'ingresso, prezzo corrente e PnL non realizzato
    E gli importi sono testi decimali

  Scenario: Operazioni di un flusso
    Dato che il flusso "Studio 9" ha eseguito un'apertura e una chiusura su "BTC"
    Quando un agente con l'accesso MCP di "anna" chiama "list_flow_operations" sul flusso "Studio 9"
    Allora lo strumento risponde con le due esecuzioni dalla più recente, ognuna con istante, asset, lato, dimensione, prezzo, commissione e PnL realizzato
    E i totali riportano 2 operazioni con PnL realizzato, commissioni e funding

  Scenario: Operazioni filtrate per asset
    Dato che il flusso "Studio 9" ha eseguito un'apertura su "BTC" e una su "ETH"
    Quando un agente con l'accesso MCP di "anna" chiama "list_flow_operations" sul flusso "Studio 9" con asset "ETH"
    Allora lo strumento risponde con la sola esecuzione su "ETH"
    E i totali riportano 1 operazione

  Scenario: Operazioni a pagine
    Dato che il flusso "Studio 9" ha 51 esecuzioni
    Quando un agente con l'accesso MCP di "anna" chiama "list_flow_operations" sul flusso "Studio 9"
    Allora lo strumento risponde con 50 esecuzioni e il riferimento della pagina successiva
    E chiamato di nuovo con quel riferimento risponde con l'esecuzione rimasta e nessuna pagina successiva

  Scenario: Riferimento di pagina non valido
    Quando un agente con l'accesso MCP di "anna" chiama "list_flow_operations" sul flusso "Studio 9" con il riferimento di pagina "non-valido"
    Allora lo strumento risponde con un errore 422 col motivo "pagina delle operazioni non valida"

  Scenario: Fonti disponibili
    Dato che l'installazione offre una fonte con un adapter che non chiede configurazione e uno che la chiede e che "anna" non ha configurato
    Quando un agente con l'accesso MCP di "anna" chiama "list_sources"
    Allora lo strumento risponde con la fonte, la sua descrizione, i suoi parametri e i due adapter
    E ogni parametro ha nome, tipo, predefinito, minimo, massimo e descrizione
    E l'adapter senza configurazione è attivabile
    E l'adapter non configurato non è attivabile e riporta il motivo
    E la risposta non contiene campi di configurazione né loro valori

  Scenario: Chiusura di una posizione
    Dato che il conto "Simulato studio 1" ha una posizione long aperta su "BTC" del flusso "Studio 9"
    Quando un agente con l'accesso MCP di "anna" chiama "close_position" sul conto "Simulato studio 1" per "BTC"
    Allora lo strumento risponde con l'esito dell'ordine eseguito: asset "BTC", dimensione eseguita, prezzo medio e commissione
    E il conto "Simulato studio 1" non ha più una posizione su "BTC"
    E "list_flow_operations" sul flusso "Studio 9" contiene l'esecuzione della chiusura

  Scenario: Chiusura senza una posizione aperta
    Dato che il conto "Simulato studio 1" non ha posizioni su "ETH"
    Quando un agente con l'accesso MCP di "anna" chiama "close_position" sul conto "Simulato studio 1" per "ETH"
    Allora lo strumento risponde con un errore 409 col motivo "nessuna posizione aperta su ETH", come la chiusura dell'API
    E nessun ordine è inviato all'exchange

  Schema dello scenario: Conto o flusso di un altro tenant
    Dato che l'utente "bruno" ha il ruolo Utente
    Quando un agente con l'accesso MCP di "bruno" chiama "<strumento>" sul <oggetto> di "anna"
    Allora lo strumento risponde con un errore 404
    E nulla del tenant di "anna" cambia

    Esempi:
      | strumento            | oggetto                   |
      | read_account_state   | conto "Simulato studio 1" |
      | close_position       | conto "Simulato studio 1" |
      | list_flow_operations | flusso "Studio 9"         |

  Scenario: Gli strumenti non parlano di credenziali
    Quando un client con l'accesso MCP di "anna" legge l'elenco degli strumenti
    Allora l'elenco contiene "read_account_state", "list_flow_operations", "list_sources" e "close_position"
    E nessuno strumento nomina credenziali, chiavi o segreti

  Schema dello scenario: Token senza il ruolo Utente
    Quando un agente con un token senza il ruolo Utente chiama "<strumento>"
    Allora la chiamata è rifiutata con 403

    Esempi:
      | strumento            |
      | read_account_state   |
      | list_flow_operations |
      | list_sources         |
      | close_position       |

# language: it
@R6.6.3
Funzionalità: R6.6.3 Conto simulato creato da un agente via MCP
  Come utente che fa lavorare un agente esterno sulla piattaforma attraverso il server MCP
  Voglio che l'agente possa creare un conto simulato nuovo, con un nome e un saldo virtuale
  Perché gli faccio avviare un flusso di studio nuovo senza creare il conto dalla dashboard

  Lo studio autonomo dei flussi usa la piattaforma solo attraverso il server MCP, e un asset sta in un solo flusso per
  conto: ogni flusso di studio nuovo chiede un conto simulato suo. Lo strumento "create_simulated_account" riceve il
  nome del conto, il nome dell'exchange come lo mostra "list_accounts" e il saldo virtuale di partenza. Chi chiama è
  l'utente autenticato dall'accesso MCP e il conto nasce solo nel suo tenant. Valgono le regole della registrazione di
  un conto simulato dalla dashboard (R6.3.2, R0.2.1): nome obbligatorio e univoco nel tenant, saldo virtuale maggiore
  di zero, exchange tra quelli dell'installazione. Lo strumento crea conti solo su un exchange che tiene un saldo
  virtuale: per un exchange che muove fondi veri o di prova risponde con un errore che lo dice e non crea nulla, perché
  i conti con credenziali si registrano solo dalla dashboard. Non riceve, non legge e non restituisce credenziali,
  chiavi o segreti (R6.6.1). Risponde con identificativo, nome ed exchange del conto creato, saldo virtuale di partenza
  e valuta; il conto compare subito in "list_accounts" e un flusso può esservi creato con "create_flow".

  Fuori ambito: rimozione di un conto, azzeramento del saldo virtuale, lettura di saldo e margine di un conto,
  registrazione di un conto con credenziali, credenziali delle fonti.

  Contesto:
    Dato che l'utente "anna" ha il ruolo Utente
    E che l'installazione offre l'exchange simulato, che tiene un saldo virtuale

  Scenario: Un agente crea un conto simulato
    Quando un agente con l'accesso MCP di "anna" chiama "create_simulated_account" con nome "Simulato studio 7", l'exchange simulato e saldo virtuale "8000"
    Allora lo strumento risponde con l'identificativo del conto, il nome "Simulato studio 7", l'exchange simulato e il saldo "8000" con la sua valuta
    E "list_accounts" con l'accesso MCP di "anna" contiene il conto "Simulato studio 7"
    E lo stato del conto "Simulato studio 7" ha saldo "8000"

  Scenario: Un flusso può essere creato sul conto appena creato
    Dato che un agente con l'accesso MCP di "anna" ha creato il conto simulato "Simulato studio 7" con saldo virtuale "8000"
    Quando l'agente chiama "create_flow" su quel conto con capitale "8000"
    Allora il flusso è creato sul conto "Simulato studio 7"

  Scenario: Il conto nasce solo nel tenant di chi chiama
    Dato che l'utente "bruno" ha il ruolo Utente
    Quando un agente con l'accesso MCP di "anna" chiama "create_simulated_account" con nome "Simulato studio 7", l'exchange simulato e saldo virtuale "8000"
    Allora "list_accounts" con l'accesso MCP di "bruno" non contiene il conto "Simulato studio 7"

  Scenario: Nome già in uso
    Dato che "anna" ha già un conto di nome "Simulato studio 7"
    Quando un agente con l'accesso MCP di "anna" chiama "create_simulated_account" con nome "Simulato studio 7", l'exchange simulato e saldo virtuale "8000"
    Allora lo strumento risponde con un errore 409 col motivo "nome del conto già in uso"
    E "anna" ha un solo conto di nome "Simulato studio 7"

  Scenario: Nome vuoto
    Quando un agente con l'accesso MCP di "anna" chiama "create_simulated_account" con nome "", l'exchange simulato e saldo virtuale "8000"
    Allora lo strumento risponde con un errore 400 che dice che il nome del conto è obbligatorio
    E "anna" non ha conti

  Schema dello scenario: Saldo virtuale non maggiore di zero
    Quando un agente con l'accesso MCP di "anna" chiama "create_simulated_account" con nome "Simulato studio 7", l'exchange simulato e saldo virtuale "<saldo>"
    Allora lo strumento risponde con un errore 400 col motivo "il saldo virtuale deve essere maggiore di zero"
    E "anna" non ha conti

    Esempi:
      | saldo |
      | 0     |
      | -100  |

  Scenario: Exchange che non tiene un saldo virtuale
    Dato che l'installazione offre un exchange che muove fondi e chiede credenziali
    Quando un agente con l'accesso MCP di "anna" chiama "create_simulated_account" con nome "Conto vero", quell'exchange e saldo virtuale "8000"
    Allora lo strumento risponde con un errore 409 col motivo "questo exchange non ha un saldo virtuale"
    E "anna" non ha conti

  Scenario: Exchange che l'installazione non offre
    Quando un agente con l'accesso MCP di "anna" chiama "create_simulated_account" con nome "Simulato studio 7", l'exchange "Inesistente" e saldo virtuale "8000"
    Allora lo strumento risponde con un errore 422 col motivo "exchange non supportato"
    E "anna" non ha conti

  Scenario: Lo strumento non parla di credenziali
    Quando un client con l'accesso MCP di "anna" legge l'elenco degli strumenti
    Allora "create_simulated_account" ha i soli parametri "name", "exchange" e "virtual_balance"
    E nessuno strumento nomina credenziali, chiavi o segreti

  Scenario: Token senza il ruolo Utente
    Quando un agente con un token senza il ruolo Utente chiama "create_simulated_account"
    Allora la chiamata è rifiutata con 403
    E nessun conto è creato

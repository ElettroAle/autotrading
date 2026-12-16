# language: it
@R1.1.3
Funzionalità: R1.1.3 Modifica versionata della configurazione
  Come utente
  Voglio modificare la configurazione di un flusso conservando le versioni precedenti
  Perché ogni ciclo sia ricostruibile con la configurazione che era in vigore e possa confrontare le versioni

  Ogni modifica accettata crea una nuova versione, numerata in ordine crescente; le versioni precedenti restano
  consultabili. Una modifica ha effetto dal ciclo successivo, mai su un ciclo in corso.
  Una modifica non valida è rifiutata con il motivo e la versione in vigore resta invariata: valgono le stesse
  regole di validità della creazione (R1.1.1) e la regola di conflitto (R1.1.2).
  Non si può togliere dal flusso un asset su cui il flusso ha una posizione aperta.
  Prima di togliere un asset il conto si riconcilia: una chiusura già eseguita entra nelle operazioni del flusso
  che ha ancora l'asset. Non si toglie nemmeno un asset su cui le operazioni del flusso aspettano ancora una
  posizione. Vale uguale dalla dashboard e dagli strumenti MCP.
  Un limite di esposizione svuotato si toglie dalla nuova versione, purché resti almeno l'altro; un limite non
  modificato resta quello in vigore.
  Il conto di un flusso non si cambia: per operare su un altro conto si crea un altro flusso.
  Il capitale allocato si modifica con R1.1.7.

  Fuori ambito: la duplicazione di un flusso, l'esportazione e l'importazione della configurazione.

  Contesto:
    Dato che "anna" ha il flusso "alfa" attivo con asset "BTC, ETH" e modello "openrouter/deepseek-chat" alla versione 1

  Scenario: Una modifica crea una nuova versione
    Quando "anna" modifica il modello del flusso "alfa" in "anthropic/claude-sonnet"
    Allora il flusso "alfa" ha la versione di configurazione 2 con modello "anthropic/claude-sonnet"
    E la versione 1 del flusso "alfa" resta consultabile con modello "openrouter/deepseek-chat"

  Scenario: Confronto tra due versioni
    Dato che il flusso "alfa" ha la versione 2 con modello "anthropic/claude-sonnet"
    Quando "anna" confronta le versioni 1 e 2 del flusso "alfa"
    Allora il confronto riporta solo la differenza sul modello, da "openrouter/deepseek-chat" a "anthropic/claude-sonnet"

  Scenario: Confronto del system prompt tra due versioni
    Dato che il flusso "alfa" ha la versione 2 con il system prompt "Opera solo a favore di tendenza."
    Quando "anna" confronta le versioni 1 e 2 del flusso "alfa"
    Allora il confronto riporta solo la differenza sul system prompt, da "predefinito" a "Opera solo a favore di tendenza."

  Scenario: Modifica non valida rifiutata
    Quando "anna" modifica l'intervallo di ciclo del flusso "alfa" in 0 minuti
    Allora la modifica è rifiutata con il motivo "intervallo di ciclo fuori da 1-1440 minuti"
    E il flusso "alfa" resta alla versione di configurazione 1

  Scenario: Non si toglie un asset con posizione aperta
    Dato che il flusso "alfa" ha una posizione aperta su "ETH"
    Quando "anna" modifica gli asset del flusso "alfa" in "BTC"
    Allora la modifica è rifiutata con il motivo "posizione aperta sull'asset da togliere: ETH"
    E il flusso "alfa" resta alla versione di configurazione 1

  Scenario: Un asset chiuso a mano e tolto subito resta nei totali del flusso
    Dato che il flusso "alfa" ha aperto uno short di 7171,1 "ETH" registrato tra le sue operazioni
    E che "anna" ha chiuso a mano la posizione "ETH" con un profitto di 87,43 USDC prima della riconciliazione del conto
    Quando "anna" modifica gli asset del flusso "alfa" in "BTC"
    Allora il flusso "alfa" ha la versione di configurazione 2 con asset "BTC"
    E il PnL realizzato del flusso "alfa" è 87,43 USDC
    E il flusso "alfa" non aspetta più una posizione su "ETH"

  Scenario: Un asset atteso dal registro non si toglie
    Dato che il flusso "alfa" ha aperto uno short di 7171,1 "ETH" registrato tra le sue operazioni
    E che la posizione "ETH" non compare più sul conto ma l'exchange non ha ancora pubblicato la sua chiusura
    Quando "anna" modifica gli asset del flusso "alfa" in "BTC"
    Allora la modifica è rifiutata con il motivo "posizione aperta sull'asset da togliere: ETH"
    E il flusso "alfa" resta alla versione di configurazione 1

  Scenario: Il conto non si cambia
    Quando "anna" modifica il conto del flusso "alfa"
    Allora la modifica è rifiutata con il motivo "il conto di un flusso non si cambia"

  Scenario: Limite di esposizione tolto dalla modifica
    Dato che "anna" ha il flusso "alfa" con esposizione massima del margine 20% e del valore 40%
    Quando "anna" modifica "alfa" togliendo l'esposizione massima del valore
    Allora la nuova versione di "alfa" ha esposizione massima del margine 20% e nessun limite sul valore

  Scenario: Non si tolgono entrambi i limiti
    Dato che "anna" ha il flusso "alfa" con esposizione massima del margine 20% e del valore 40%
    Quando "anna" modifica "alfa" togliendo entrambi i limiti di esposizione
    Allora la modifica viene rifiutata perché serve almeno un limite di esposizione

  Scenario: Un limite non inviato resta in vigore
    Dato che "anna" ha il flusso "alfa" con esposizione massima del margine 20% e del valore 40%
    Quando "anna" modifica solo le istruzioni di "alfa"
    Allora la nuova versione di "alfa" ha esposizione massima del margine 20% e del valore 40%

# language: it
@R5.5.10
Funzionalità: R5.5.10 Stop loss predefinito disattivabile
  Come utente
  Voglio poter spegnere lo stop loss predefinito di un flusso
  Perché una strategia che chiude e inverte da sé non sia chiusa prima dallo stop

  Lo stop loss predefinito (R3.1.2) vale da 0,1 a 50, oppure 0: nessuno stop predefinito. Non indicato resta 5, e i
  flussi esistenti non cambiano.

  Regole.
  - Con 0 un'apertura senza stop dell'agente non ha alcun ordine di stop loss, e una posizione senza stop non ne riceve
    uno al ciclo successivo.
  - Con 0 uno stop indicato dall'agente vale com'è, senza limite di distanza.
  - Lo stop loss già in vigore su una posizione aperta resta.
  - Anche lo stop della strategia classica «Forza relativa» accetta 0.

  Contesto:
    Dato che "anna" ha il flusso "alfa" attivo con asset "BTC", stop loss predefinito 0% e nessun take profit predefinito

  Scenario: Stop spento
    Quando "alfa" apre long su "BTC" al prezzo d'ingresso 60000 senza piano di uscita
    Allora sull'exchange non c'è un ordine di stop loss per "alfa" su "BTC"

  Scenario: Stop dell'agente con lo stop predefinito spento
    Quando "alfa" apre long su "BTC" al prezzo d'ingresso 60000 con stop 30000
    Allora sull'exchange c'è un ordine di stop loss a 30000 sull'intera posizione di "alfa" su "BTC"

  Scenario: Posizione senza stop al ciclo successivo
    Dato che "alfa" ha una posizione long su "BTC" con prezzo d'ingresso 60000 e nessun ordine di stop loss sull'exchange
    Quando "alfa" esegue un altro ciclo
    Allora sull'exchange non c'è un ordine di stop loss per "alfa" su "BTC"

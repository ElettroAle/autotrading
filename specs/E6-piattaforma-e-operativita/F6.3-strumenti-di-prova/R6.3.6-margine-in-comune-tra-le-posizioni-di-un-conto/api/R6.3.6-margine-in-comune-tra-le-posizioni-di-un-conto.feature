# language: it
@R6.3.6
Funzionalità: R6.3.6 Margine in comune tra le posizioni di un conto
  Come utente
  Voglio scegliere per ogni conto se le posizioni hanno il margine isolato o in comune
  Perché con il margine in comune una posizione in forte perdita non sia chiusa da sola mentre le altre guadagnano

  La scelta vale per il conto, simulato o su un exchange. Il valore predefinito è "isolato": chi non sceglie non
  vede alcun cambiamento. Con il margine in comune tutte le posizioni del conto sono garantite dal saldo del conto,
  anche quelle di flussi diversi: una posizione può perdere più del suo margine.
  La scelta si cambia solo quando il conto non ha posizioni aperte né ordini in attesa.
  Si legge e si cambia dalla dashboard, dall'API e dal server MCP, sempre con l'accesso dell'utente.
  Un asset che l'exchange ammette solo con margine isolato si apre isolato anche su un conto con margine in comune.

  Scenario: Cambio con una posizione aperta
    Dato un conto con una posizione aperta
    Quando l'utente cambia il margine del conto
    Allora la richiesta è rifiutata con il motivo
    E il margine del conto resta quello di prima

  Scenario: Scelta di un altro tenant
    Dato un conto di un altro utente
    Quando l'utente ne cambia il margine
    Allora la richiesta è rifiutata come conto inesistente

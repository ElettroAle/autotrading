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

  Scenario: Un agente sceglie il margine di un conto
    Dato un conto dell'utente senza posizioni aperte né ordini in attesa
    Quando un agente sceglie il margine in comune con lo strumento del margine del conto
    Allora la lettura dei conti dell'agente riporta il margine in comune

  Scenario: Richiesta senza accesso rifiutata
    Dato un conto dell'utente senza posizioni aperte né ordini in attesa
    Quando un client MCP senza accesso cambia il margine del conto
    Allora la richiesta è rifiutata
    E il margine del conto resta quello di prima

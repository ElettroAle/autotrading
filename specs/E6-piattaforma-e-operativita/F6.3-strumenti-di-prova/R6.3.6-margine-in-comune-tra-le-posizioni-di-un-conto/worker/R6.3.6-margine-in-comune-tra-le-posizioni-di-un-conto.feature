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

  Scenario: Predefinito isolato
    Dato un conto su cui l'utente non ha scelto il margine
    Quando un flusso apre una posizione
    Allora la posizione ha margine isolato

  Scenario: Conto con margine in comune
    Dato un conto senza posizioni aperte né ordini in attesa
    Quando l'utente sceglie il margine in comune e un flusso apre una posizione
    Allora la posizione ha margine in comune

  Scenario: Asset ammesso solo isolato
    Dato un conto con margine in comune e un asset che l'exchange ammette solo con margine isolato
    Quando un flusso apre una posizione su quell'asset
    Allora la posizione ha margine isolato

  Scenario: Simulato, posizione in forte perdita coperta dalle altre
    Dato un conto simulato con margine in comune e due posizioni, una in perdita oltre il suo margine
    E il valore del conto sopra il margine di mantenimento delle posizioni in comune
    Quando la simulazione legge i prezzi
    Allora nessuna posizione è chiusa

  Scenario: Simulato, liquidazione del conto
    Dato un conto simulato con margine in comune
    Quando il valore che garantisce le posizioni in comune scende al loro margine di mantenimento
    Allora tutte le posizioni in comune sono chiuse ai prezzi letti
    E lo storico le riporta come liquidate
    E il saldo del conto non scende sotto zero

  Scenario: Simulato isolato invariato
    Dato un conto simulato con margine isolato
    Quando il prezzo di un asset raggiunge il prezzo di liquidazione della sua posizione
    Allora è chiusa solo quella posizione e perde al più il suo margine

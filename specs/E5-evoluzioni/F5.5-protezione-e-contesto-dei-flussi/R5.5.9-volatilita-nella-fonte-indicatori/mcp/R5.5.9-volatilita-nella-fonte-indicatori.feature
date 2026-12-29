# language: it
@R5.5.9
Funzionalità: R5.5.9 Volatilità degli ultimi giorni nella fonte indicatori
  Come utente
  Voglio che l'agente riceva quanto si è mosso ogni asset negli ultimi giorni, anche per i flussi modificati con gli
  strumenti MCP
  Perché un flusso possa applicare una regola che confronta gli asset più calmi con quelli più agitati

  Impostazione dell'adapter del mercato nella fonte indicatori: «volatilita_giorni», elenco di giorni da 2 a 3650,
  vuoto di default. Vuoto, l'agente riceve ciò che riceve oggi.

  Regole.
  - La volatilità di N giorni è la deviazione standard campionaria delle variazioni percentuali delle ultime N
    chiusure giornaliere chiuse, ciascuna rispetto alla precedente. L'agente la riceve come
    «tendenza.volatilita_Ng».
  - Se le giornate chiuse sono N o meno, il valore compare tra i dati mancanti e gli altri arrivano.

  Scenario: Volatilità scelta dagli strumenti
    Quando il client MCP di "anna" sceglie per "alfa" la volatilità a 30 giorni
    Allora il dettaglio di "alfa" letto dagli strumenti riporta la volatilità a 30 giorni

  Scenario: Richiesta senza accesso
    Quando un client MCP senza accesso chiede di modificare un flusso
    Allora la richiesta è rifiutata come non autenticata

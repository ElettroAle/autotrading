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

  Scenario: Volatilità calcolata sulle chiusure giornaliere
    Dato un flusso con la fonte indicatori attiva e «volatilita_giorni» 2
    E le chiusure giornaliere dell'asset sono 100, 110 e 99
    Quando la fonte indicatori legge un asset
    Allora l'agente riceve «tendenza.volatilita_2g» circa 14,1421

  Scenario: Senza il parametro nulla cambia
    Dato un flusso con la fonte indicatori attiva senza «volatilita_giorni»
    Quando la fonte indicatori legge un asset
    Allora l'agente non riceve alcun valore di volatilità e le candele giornaliere non sono chieste

  Scenario: Storico troppo corto
    Dato un flusso con la fonte indicatori attiva e «volatilita_giorni» 30
    E l'asset ha solo 30 giornate chiuse
    Quando la fonte indicatori legge un asset
    Allora «tendenza.volatilita_30g» compare tra i dati mancanti

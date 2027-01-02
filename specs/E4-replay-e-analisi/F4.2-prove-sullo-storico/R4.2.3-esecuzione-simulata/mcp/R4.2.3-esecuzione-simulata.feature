# language: it
@R4.2.3
Funzionalità: R4.2.3 Esecuzione simulata degli ordini
  Come utente
  Voglio che la prova esegua gli ordini come li eseguirebbe l'exchange
  Perché costi, stop e funding pesino sul risultato come nel mercato vero

  Gli strumenti MCP leggono le posizioni chiuse dalla prova con il motivo.

  Contesto:
    Dato che "anna" ha il flusso "alfa" alla versione 3 con la strategia "Forza relativa" e l'intervallo di 60 minuti

  Scenario: Posizioni chiuse dagli strumenti MCP
    Dato che "anna" ha una posizione di prova con stop a 59000
    E che la candela successiva scende a 58900
    Quando il worker esegue la prova di "anna"
    Allora con gli strumenti MCP "anna" legge la posizione chiusa con motivo "stop loss"

  Scenario: Richiesta senza accesso
    Quando un client senza accesso chiede gli strumenti delle prove
    Allora la richiesta è rifiutata

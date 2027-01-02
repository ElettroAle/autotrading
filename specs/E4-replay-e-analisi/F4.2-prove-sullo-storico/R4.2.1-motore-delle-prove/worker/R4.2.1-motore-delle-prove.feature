# language: it
@R4.2.1
Funzionalità: R4.2.1 Motore delle prove sullo storico
  Come utente
  Voglio provare un flusso sullo storico, con capitale virtuale
  Perché veda che cosa avrebbe fatto la sua strategia prima di affidarle denaro vero

  Il worker esegue le prove in coda, una alla volta per utente, con lo stesso grafo del ciclo dei flussi veri.

  Contesto:
    Dato che "anna" ha il flusso "alfa" alla versione 3 con la strategia "Forza relativa" e l'intervallo di 60 minuti

  Scenario: Una alla volta
    Dato che "anna" ha chiesto due prove
    Quando il worker esegue la coda
    Allora mentre la prima era in esecuzione la seconda era "in coda"
    E la seconda parte dopo la fine della prima

  Scenario: Annullamento
    Dato che "anna" ha una prova in esecuzione
    Quando "anna" la annulla dopo 3 cicli
    Allora la prova è "annullata"
    E conserva i 3 cicli già simulati

  Scenario: Riavvio del worker
    Dato che il worker si è fermato durante la prova di "anna"
    Quando il worker riparte
    Allora la prova torna "in coda" senza cicli
    E rieseguita è "conclusa" con 48 cicli

  Scenario: Risultati della prova
    Dato che il mercato di "BTC" sale e quello di "ETH" scende
    Quando il worker esegue la prova di "anna"
    Allora la prova è "conclusa" all'avanzamento di 48 cicli su 48
    E riporta l'equity nel tempo accanto al solo detenere BTC
    E riporta rendimento, drawdown peggiore, operazioni, percentuale vinte, commissioni e funding
    E ogni ciclo riporta le decisioni con il motivo della strategia
    E il flusso "alfa", i suoi cicli e il conto non sono cambiati

  Scenario: Storico non disponibile
    Dato che lo storico del mercato non risponde
    Quando il worker esegue la prova di "anna"
    Allora la prova è "fallita" con il motivo

  Scenario: Il flusso vero non cambia
    Dato che "anna" ha il flusso "gamma" con intervallo 60 minuti e modello "openrouter/deepseek-chat", fonti indicatori, sentiment di alternative.me e notizie RSS
    Quando il worker esegue la prova confermata di "gamma"
    Allora la prova è "conclusa"
    E il flusso vero non cambia: né memoria, né note, né cicli

  Scenario: Costo delle chiamate
    Dato che "anna" ha il flusso "gamma" con intervallo 60 minuti e modello "openrouter/deepseek-chat", fonti indicatori, sentiment di alternative.me e notizie RSS
    Quando il worker esegue la prova confermata di "gamma"
    Allora il costo vero delle chiamate è nei cicli della prova
    E il costo vero delle chiamate è nel risultato

  Scenario: Errore permanente del fornitore
    Dato che "anna" ha il flusso "gamma" con intervallo 60 minuti e modello "openrouter/deepseek-chat", fonti indicatori, sentiment di alternative.me e notizie RSS
    E il fornitore rifiuta la chiave
    Quando il worker esegue la prova confermata di "gamma"
    Allora la prova è "fallita" con il motivo del fornitore

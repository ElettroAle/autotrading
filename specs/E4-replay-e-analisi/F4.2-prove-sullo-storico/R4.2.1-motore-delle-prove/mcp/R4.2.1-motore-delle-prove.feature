# language: it
@R4.2.1
Funzionalità: R4.2.1 Motore delle prove sullo storico
  Come utente
  Voglio provare un flusso sullo storico, con capitale virtuale
  Perché veda che cosa avrebbe fatto la sua strategia prima di affidarle denaro vero

  Gli strumenti MCP usano gli stessi casi d'uso dell'API, con l'accesso Entra dell'utente.

  Contesto:
    Dato che "anna" ha il flusso "alfa" alla versione 3 con la strategia "Forza relativa" e l'intervallo di 60 minuti

  Scenario: Prove dagli strumenti MCP
    Quando "anna" stima e avvia con conferma una prova con gli strumenti MCP
    E il worker esegue la coda delle prove
    Allora con gli strumenti MCP "anna" elenca la prova "conclusa" e ne legge risultati e cicli
    Quando "anna" chiede con gli strumenti MCP di annullarla
    Allora lo strumento risponde che la prova è conclusa
    Quando "anna" la cancella con gli strumenti MCP
    Allora l'elenco delle prove è vuoto

  Scenario: Prova discrezionale dagli strumenti MCP
    Dato che "anna" ha il flusso "gamma" con intervallo 60 minuti e modello "openrouter/deepseek-chat", fonti indicatori, sentiment di alternative.me e notizie RSS
    Quando "anna" stima la prova di "gamma" con gli strumenti MCP
    Allora lo strumento dice 48 cicli, 48 chiamate al modello e il costo stimato
    Quando "anna" la avvia con conferma con gli strumenti MCP
    E il worker esegue la coda delle prove
    Allora con gli strumenti MCP "anna" legge il costo vero delle chiamate

  Scenario: Richiesta senza accesso
    Quando un client senza accesso chiede gli strumenti delle prove
    Allora la richiesta è rifiutata

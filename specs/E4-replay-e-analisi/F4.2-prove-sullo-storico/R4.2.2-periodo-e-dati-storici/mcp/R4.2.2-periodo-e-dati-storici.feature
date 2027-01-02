# language: it
@R4.2.2
Funzionalità: R4.2.2 Periodo e dati storici della prova
  Come utente
  Voglio provare la strategia su un periodo passato visto come allora
  Perché il risultato non usi informazioni che la strategia non avrebbe avuto

  Gli stessi controlli dell'API.

  Contesto:
    Dato che "anna" ha il flusso "alfa" alla versione 3 con la strategia "Forza relativa" e l'intervallo di 60 minuti

  Scenario: Periodo non valido dagli strumenti MCP
    Quando "anna" chiede con gli strumenti MCP la stima di una prova che finisce nel futuro
    Allora lo strumento risponde "il periodo del replay deve essere passato"

  Scenario: Richiesta senza accesso
    Quando un client senza accesso chiede gli strumenti delle prove
    Allora la richiesta è rifiutata

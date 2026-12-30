# language: it
@R7.2.7
Funzionalità: R7.2.7 Strategia classica «Bassa volatilità», dagli strumenti MCP
  Come utente
  Voglio scegliere la bassa volatilità dagli strumenti MCP
  Perché anche i flussi gestiti da un agente possano usarla

  Scenario: Scelta dagli strumenti MCP
    Quando il client MCP di "anna" passa "alfa" alla strategia "bassa_volatilita"
    Allora il dettaglio di "alfa" letto dagli strumenti riporta la strategia e i suoi parametri

  Scenario: Senza accesso
    Quando un client MCP senza accesso chiede di modificare un flusso
    Allora la richiesta è rifiutata come non autenticata

# language: it
@R5.5.10
Funzionalità: R5.5.10 Stop loss predefinito disattivabile, dagli strumenti MCP
  Come utente
  Voglio spegnere lo stop loss predefinito dagli strumenti MCP
  Perché anche i flussi gestiti da un agente possano lavorare senza

  Scenario: Spento dagli strumenti MCP
    Quando il client MCP di "anna" spegne lo stop predefinito di "alfa"
    Allora il dettaglio di "alfa" letto dagli strumenti riporta lo stop predefinito 0

  Scenario: Senza accesso
    Quando un client MCP senza accesso chiede di modificare un flusso
    Allora la richiesta è rifiutata come non autenticata

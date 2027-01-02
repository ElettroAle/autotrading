# language: it
@R4.2.5
Funzionalità: R4.2.5 Data di cutoff dei modelli
  Come utente
  Voglio sapere se il modello poteva già conoscere il periodo di una prova
  Perché non mi fidi di un risultato viziato

  Gli strumenti MCP usano gli stessi casi d'uso dell'API, con l'accesso Entra dell'utente.

  Contesto:
    Dato che "anna" ha il flusso "alfa" con intervallo 60 minuti e modello "openrouter/deepseek-chat", fonti indicatori, sentiment di alternative.me e notizie RSS

  Scenario: Cutoff dagli strumenti MCP
    Dato che il catalogo non dichiara il cutoff del modello
    Quando "anna" indica con gli strumenti MCP il cutoff 1 luglio 2026
    E "anna" stima con gli strumenti MCP una prova da giugno 2026
    Allora lo strumento avvisa che il periodo precede il cutoff

  Scenario: Richiesta senza accesso
    Quando un client senza accesso indica il cutoff di un modello
    Allora la richiesta è rifiutata

# language: it
@R2.2.8
Funzionalità: R2.2.8 Equity curve più granulare
  Come utente
  Voglio vedere il valore del flusso anche fra un ciclo e l'altro, dalla dashboard e dagli strumenti MCP
  Perché ne segua l'andamento anche quando i cicli sono pochi

  La curva del flusso mostra il valore anche fra un ciclo e l'altro, con il pallino solo sui cicli. Vincolo del
  proprietario: senza costo per le prestazioni, quindi nessuna richiesta in più all'exchange e al più 1000 punti
  disegnati. Vale dal rilascio in poi.

  Fuori ambito: statistiche, classifica, limiti di perdita, che restano sui valori dei cicli; curva del confronto.

  Scenario: Dagli strumenti MCP
    Quando un client MCP autenticato legge l'equity curve di un flusso
    Allora riceve i punti, con indicato quali sono di un ciclo

  Scenario: Senza accesso
    Quando un client MCP senza accesso legge l'equity curve di un flusso
    Allora la richiesta è rifiutata come non autenticata

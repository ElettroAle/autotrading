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

  Scenario: Periodo lungo
    Dato un flusso con 200 punti di ciclo e 5000 punti fra i cicli nel periodo scelto
    Quando guardo l'equity curve
    Allora vedo al più 1000 punti
    E tutti i punti dei cicli sono presenti

  Scenario: Più cicli del limite
    Dato un flusso con più di 1000 cicli nel periodo scelto
    Quando guardo l'equity curve
    Allora vedo tutti i punti dei cicli e nessun punto fra i cicli

  Scenario: Le statistiche non cambiano
    Dato un flusso con valori registrati fra i cicli
    Allora rendimento, perdita massima e classifica si calcolano come prima, sui valori dei cicli

  Scenario: La curva si calcola una sola volta per lettura
    Dato un flusso con cicli e molti valori letti fra un ciclo e l'altro
    Quando l'utente legge la curva dettagliata del flusso con la variazione di ogni punto
    Allora i punti della curva sono calcolati una sola volta
    E punti e variazioni sono quelli di prima

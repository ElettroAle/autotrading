# language: it
@R2.4.4
Funzionalità: R2.4.4 Confronto senza limite di flussi
  Come utente
  Voglio confrontare quanti flussi voglio, anche tutti insieme
  Perché con molti flussi non mi basta vederne cinque alla volta

  Il confronto delle equity curve accetta qualsiasi numero di flussi e la classifica ha «Seleziona tutti» e
  «Deseleziona tutti». Supera il limite di cinque di R2.4.3. Non ha una parte MCP: la scelta dei flussi e il
  grafico sovrapposto esistono solo nella pagina, e l'equity di ogni flusso si legge già con gli strumenti MCP.

  Fuori ambito: granularità della curva del confronto, che resta ai cicli.

  Contesto:
    Dato che sono un utente con 12 flussi in classifica

  Scenario: Più di cinque flussi a confronto
    Quando seleziono 8 flussi e apro il confronto
    Allora il grafico mostra 8 curve, ciascuna distinguibile per colore o tratto e nominata in legenda

  Scenario: Seleziona tutti
    Quando scelgo «Seleziona tutti» nella classifica
    Allora i 12 flussi risultano selezionati

  Scenario: Deseleziona tutti
    Dato che ho selezionato tutti i flussi
    Quando scelgo «Deseleziona tutti»
    Allora nessun flusso risulta selezionato

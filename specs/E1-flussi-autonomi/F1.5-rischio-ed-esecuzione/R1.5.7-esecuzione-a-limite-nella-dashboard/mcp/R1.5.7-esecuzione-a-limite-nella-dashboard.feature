# language: it
@R1.5.7
Funzionalità: R1.5.7 Esecuzione a limite nella dashboard e negli strumenti MCP
  Come utente
  Voglio scegliere l'esecuzione di un flusso e vedere i suoi ordini in attesa
  Perché so in ogni momento che cosa il flusso ha chiesto all'exchange e che cosa ha ottenuto

  Scenario: Strumenti MCP
    Quando un client MCP crea o modifica un flusso
    Allora può indicare l'esecuzione e il tempo di attesa
    E lo stato del flusso letto via MCP elenca gli ordini in attesa

# language: it
@R1.5.7
Funzionalità: R1.5.7 Esecuzione a limite nella dashboard e negli strumenti MCP
  Come utente
  Voglio scegliere l'esecuzione di un flusso e vedere i suoi ordini in attesa
  Perché so in ogni momento che cosa il flusso ha chiesto all'exchange e che cosa ha ottenuto

  Scenario: Ordini in attesa nella pagina del flusso
    Dato che il flusso ha un'apertura long di BTC in attesa
    Quando "anna" apre la pagina del flusso
    Allora vede l'elenco "Ordini in attesa" con asset, lato, apertura o chiusura, prezzo, quantità, quantità eseguita e scadenza
    E senza ordini in attesa l'elenco non compare

  Scenario: Come è stato eseguito un ordine nello storico
    Dato che un ordine del flusso è stato concluso in parte a limite e in parte a mercato
    Quando "anna" apre le operazioni del flusso
    Allora l'operazione riporta la quantità eseguita a limite e quella a mercato

  Scenario: Confronto tra versioni
    Dato che "anna" ha cambiato l'esecuzione del flusso da "a mercato" a "a limite"
    Quando confronta le due versioni
    Allora il confronto mostra l'esecuzione e il tempo di attesa cambiati

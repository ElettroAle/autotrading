# language: it
@R6.5.7
Funzionalità: R6.5.7 Il grafico prima degli asset
  Come utente
  Voglio nella panoramica del flusso l'equity curve subito dopo il riepilogo
  Perché veda l'andamento del flusso senza scorrere le sezioni degli asset

  Nella panoramica del flusso l'equity curve sta subito dopo il riepilogo, prima della classifica della strategia, della
  lista delle monete e dell'ultima decisione. Nessuno strumento MCP: cambia solo la disposizione della pagina.

  Scenario: Ordine della panoramica
    Dato che apro la panoramica di un flusso con cicli eseguiti
    Allora l'equity curve compare subito dopo il riepilogo
    E classifica, lista delle monete e ultima decisione compaiono dopo l'equity curve

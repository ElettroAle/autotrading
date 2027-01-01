# language: it
@R2.2.9
Funzionalità: R2.2.9 Vista complessiva del conto
  Come utente
  Voglio vedere insieme tutti i flussi di un conto
  Perché io sappia quanto rende e quanto rischia il conto nel suo insieme, senza sommare a mano

  Sta nella pagina del conto, in una scheda "Totale", accanto a quelle che ci sono. La scheda compare solo se il
  conto ha due o più flussi: con uno solo, o nessuno, la pagina resta com'è. L'elenco dei flussi, la pagina del
  flusso, la classifica e il confronto non cambiano.
  La scheda mostra, dall'alto:
  1. il totale: valore, guadagno in USDC e in percentuale sul capitale dei flussi, nel periodo scelto;
  2. il grafico del valore nel tempo: la linea del totale e, a richiesta, una linea per ogni flusso;
  3. i flussi del conto: per ciascuno valore, guadagno nel periodo e peso sul totale, con il collegamento al flusso;
  4. le posizioni per asset: quanto c'è in tutto sull'asset, e aprendo la riga la quota di ogni flusso.
  Su un asset condiviso la pagina del flusso mostra accanto alla posizione la scritta "condiviso", che porta alla
  riga dell'asset nella vista complessiva. Le esposizioni al rialzo e al ribasso sono mostrate separate e come somma.
  Il periodo si sceglie come nella pagina del flusso. La scheda si legge bene da telefono.
  Gli stessi dati si leggono dall'API e dal server MCP.

  Scenario: Lettura da un agente
    Dato un conto con due flussi
    Quando un agente chiede la vista complessiva del conto
    Allora riceve totale, flussi e posizioni per asset con le quote

  Scenario: Lettura senza accesso rifiutata
    Dato un conto con due flussi
    Quando un client MCP senza accesso chiede la vista complessiva del conto
    Allora la richiesta è rifiutata senza leggere nulla

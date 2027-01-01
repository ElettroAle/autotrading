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

  Scenario: Con un solo flusso la pagina non cambia
    Dato un conto con un solo flusso
    Quando l'utente apre la pagina del conto
    Allora la scheda "Totale" non c'è

  Scenario: Totale del conto
    Dato un conto con il flusso "alfa" che guadagna 120 USDC e il flusso "beta" che perde 40 USDC
    Quando l'utente apre la scheda "Totale"
    Allora vede un guadagno complessivo di 80 USDC
    E vede il guadagno di ciascun flusso e il collegamento alla sua pagina

  Scenario: Grafico del totale
    Dato un conto con due flussi con una storia di valori
    Quando l'utente apre la scheda "Totale"
    Allora vede la linea del valore complessivo
    E può aggiungere e togliere la linea di ogni flusso

  Scenario: Posizioni accorpate per asset
    Dato "alfa" con 10 SOL al rialzo e "beta" con 4 SOL al ribasso
    Quando l'utente guarda le posizioni della scheda "Totale"
    Allora vede una sola riga "SOL" al rialzo di 6 SOL
    E aprendola vede le quote di "alfa" e di "beta" con ingresso, stop e risultato

  Scenario: Asset non condiviso
    Dato "alfa" con una posizione su un asset che nessun altro flusso ha
    Quando l'utente guarda le posizioni della scheda "Totale"
    Allora la riga dell'asset mostra la posizione di "alfa"

  Scenario: Dalla pagina del flusso alla vista complessiva
    Dato un asset condiviso fra "alfa" e "beta"
    Quando l'utente, nella pagina di "alfa", segue la scritta "condiviso"
    Allora arriva alla riga dell'asset nella scheda "Totale" del conto

  Scenario: Periodo scelto
    Dato la scheda "Totale" aperta
    Quando l'utente sceglie il periodo di 7 giorni
    Allora totale, grafico e guadagni dei flussi riguardano gli ultimi 7 giorni

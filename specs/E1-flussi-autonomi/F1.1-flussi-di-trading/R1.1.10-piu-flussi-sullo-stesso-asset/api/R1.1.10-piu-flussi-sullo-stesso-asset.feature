# language: it
@R1.1.10
Funzionalità: R1.1.10 Più flussi sullo stesso asset dello stesso conto
  Come utente
  Voglio collegare più flussi allo stesso conto anche se lavorano sugli stessi asset
  Perché io possa usare più strategie, o la stessa a ore diverse, con un solo conto

  Non c'è niente da configurare. Un asset diventa condiviso quando lo hanno due o più flussi dello stesso
  conto, e smette di esserlo quando ne resta uno. Finché un asset lo ha un solo flusso, tutto funziona come prima.
  Su un asset condiviso ogni flusso ha la sua quota: direzione, quantità, prezzo di ingresso, stop loss e take
  profit propri. Sull'exchange c'è una sola posizione, pari alla somma delle quote (le quote al rialzo meno quelle
  al ribasso).
  Ogni flusso apre, aumenta, riduce e chiude solo la propria quota, e vede solo quella. La piattaforma manda
  all'exchange un ordine della stessa quantità, che cambia la somma.
  Guadagni e perdite di un flusso si calcolano sul suo prezzo di ingresso. Le commissioni di un ordine sono del flusso
  che lo ha chiesto. Il funding di un'ora si divide secondo le quote: chi è al rialzo e chi è al ribasso lo ricevono o
  lo pagano ciascuno per la propria quantità, e la somma è quella dell'exchange.
  La leva dell'asset sull'exchange è la più bassa fra quelle dei flussi che lo hanno.
  Gli stop delle singole quote li sorveglia la piattaforma. In più sull'exchange c'è uno stop, attivo anche a
  piattaforma ferma, per la quantità della posizione complessiva che appartiene a flussi con lo stop: la parte di un
  flusso senza stop resta senza stop, come oggi.
  Fermare, archiviare, incassare o chiudere in emergenza un flusso tocca solo le sue quote. La chiusura manuale di un
  asset dal conto chiude le quote di tutti.
  I limiti di un flusso valgono sulle sue quote; il limite di esposizione del conto somma le quote di ogni
  direzione senza compensarle.
  Supera il divieto di R1.1.2 sugli asset in comune, che decade. Vale per i conti simulati e veri, in dashboard,
  API e server MCP.

  Regola: chi non condivide non vede differenze

    Scenario: Secondo flusso con un asset in comune ammesso
      Dato il flusso "alfa" con gli asset "BTC" e "SOL" sul conto "principale"
      Quando l'utente crea il flusso "beta" con l'asset "SOL" sullo stesso conto
      Allora la creazione è accettata

  Regola: quando la condivisione inizia e finisce

    Scenario: Un flusso si aggiunge a una posizione già aperta
      Dato "alfa" con una posizione aperta su "SOL"
      Quando l'utente avvia "beta" con l'asset "SOL" sullo stesso conto
      Allora la posizione aperta resta interamente di "alfa" e "beta" parte senza quota

    Scenario: Resta un solo flusso
      Dato "alfa" e "beta" con l'asset "SOL" in comune
      Quando "beta" è fermato chiudendo le posizioni
      Allora la posizione sull'exchange è la quota di "alfa", con il suo stop sull'exchange

  Regola: chiusure e liquidazione

    Contesto:
      Dato i flussi "alfa" e "beta" con quote aperte sullo stesso asset dello stesso conto

    Scenario: Fermare un flusso chiudendo le posizioni
      Quando l'utente ferma "alfa" chiudendo le posizioni
      Allora le quote di "alfa" sono chiuse e quelle di "beta" restano aperte

    Scenario: Chiusura manuale dal conto
      Quando l'utente chiude la posizione sull'asset dal conto
      Allora le quote di tutti i flussi sono chiuse allo stesso prezzo

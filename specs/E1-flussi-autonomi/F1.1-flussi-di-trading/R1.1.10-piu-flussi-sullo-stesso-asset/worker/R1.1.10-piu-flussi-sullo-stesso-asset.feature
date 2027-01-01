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

  Regola: ogni flusso ha la sua quota

    Contesto:
      Dato i flussi "alfa" e "beta" sullo stesso conto con l'asset "SOL"
      E "alfa" con una quota al rialzo di 10 SOL entrata a 100

    Scenario: Due flussi nella stessa direzione
      Quando "beta" apre al rialzo 5 SOL a 110
      Allora la posizione sull'exchange è al rialzo di 15 SOL
      E "alfa" vede 10 SOL entrati a 100 e "beta" 5 SOL entrati a 110

    Scenario: Due flussi in direzioni opposte
      Quando "beta" apre al ribasso 4 SOL a 110
      Allora la piattaforma vende 4 SOL
      E la posizione sull'exchange è al rialzo di 6 SOL
      E "alfa" vede la sua quota al rialzo di 10 SOL e "beta" la sua al ribasso di 4 SOL

    Scenario: Le quote opposte si annullano
      Quando "beta" apre al ribasso 10 SOL
      Allora sull'exchange non resta nessuna posizione su "SOL"
      E "alfa" e "beta" mantengono ciascuno la propria quota aperta

    Scenario: La somma cambia direzione
      Quando "beta" apre al ribasso 16 SOL
      Allora la posizione sull'exchange è al ribasso di 6 SOL

    Scenario: Chiusura di una quota
      Dato "beta" con una quota al ribasso di 4 SOL entrata a 110
      Quando "alfa" chiude la sua quota a 120
      Allora la posizione sull'exchange è al ribasso di 4 SOL
      E "alfa" realizza 200 USDC di guadagno, meno le sue commissioni
      E la quota di "beta" resta aperta con ingresso a 110

    Scenario: Funding diviso secondo le quote
      Dato "beta" con una quota al ribasso di 4 SOL
      E un funding con cui chi è al rialzo paga 1 USDC ogni 10 SOL
      Quando l'exchange addebita il funding sulla posizione di 6 SOL
      Allora "alfa" paga 1 USDC e "beta" incassa 0,40 USDC

  Regola: gli stop valgono per quota

    Contesto:
      Dato i flussi "alfa" e "beta" sullo stesso conto con l'asset "SOL"
      E "alfa" con 10 SOL al rialzo, stop a 80
      E "beta" con 4 SOL al ribasso, stop a 130

    Scenario: Scatta lo stop di un flusso
      Quando il prezzo scende a 80
      Allora la quota di "alfa" è chiusa
      E la quota di "beta" resta aperta
      E la posizione sull'exchange è al ribasso di 4 SOL

    Scenario: Scatta lo stop della quota contraria alla posizione complessiva
      Quando il prezzo sale a 130
      Allora la quota di "beta" è chiusa
      E la posizione sull'exchange è al rialzo di 10 SOL

    Scenario: La posizione complessiva è protetta sull'exchange
      Quando le quote sono aperte
      Allora sull'exchange c'è uno stop per l'intera posizione complessiva

    Scenario: Un flusso senza stop non riceve uno stop
      Dato "beta" con 5 SOL al rialzo senza stop, oltre alla quota di "alfa"
      Quando le quote sono aperte
      Allora lo stop sull'exchange copre al più la quantità dei flussi che hanno lo stop

    Scenario: Protezione aggiornata quando cambia la somma
      Quando "beta" chiude la sua quota
      Allora lo stop sull'exchange copre i 10 SOL rimasti

  Regola: chi non condivide non vede differenze

    Scenario: Un solo flusso sul conto
      Dato un conto con un solo flusso
      Quando il flusso apre, protegge e chiude una posizione
      Allora ordini, stop, risultati e storico sono quelli di oggi

  Regola: chiusure e liquidazione

    Contesto:
      Dato i flussi "alfa" e "beta" con quote aperte sullo stesso asset dello stesso conto

    Scenario: Liquidazione della posizione complessiva
      Quando l'exchange liquida la posizione
      Allora tutte le quote sull'asset sono chiuse al prezzo di liquidazione
      E il costo della liquidazione va alle quote nella direzione della posizione, in proporzione alla quantità

    Scenario: Posizione diversa dalla somma delle quote
      Quando la posizione letta dall'exchange non è la somma delle quote
      Allora la piattaforma apre un allarme sul conto e non fa nuove aperture sull'asset

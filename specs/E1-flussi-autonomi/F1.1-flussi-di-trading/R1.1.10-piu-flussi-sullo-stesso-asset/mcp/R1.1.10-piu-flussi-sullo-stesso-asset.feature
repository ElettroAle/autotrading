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

  Regola: dashboard, API e MCP

    Scenario: Lettura delle quote
      Dato due flussi con quote sullo stesso asset
      Quando l'utente o un agente legge lo stato di un flusso e quello del conto
      Allora il flusso mostra la sua quota e il conto la posizione complessiva con le quote di ogni flusso

    Scenario: Richiesta senza accesso rifiutata
      Quando un client MCP senza accesso legge lo stato di un conto
      Allora la richiesta è rifiutata senza leggere nulla

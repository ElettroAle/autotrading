# language: it
@R3.1.2
Funzionalità: R3.1.2 Stop loss e take profit sull'exchange
  Come utente
  Voglio che ogni posizione aperta da un flusso abbia stop loss e take profit attivi sull'exchange
  Perché la posizione resta protetta tra un ciclo e l'altro, anche se la piattaforma è ferma

  Ogni flusso ha uno stop loss predefinito, obbligatorio: una percentuale di distanza dal prezzo d'ingresso, tra
  0,1 e 50, pari a 5 se non indicata, oppure 0 per non averlo (R5.5.10). I flussi che esistono già ricevono 5. Il take profit predefinito è facoltativo:
  una percentuale maggiore di 0 dal prezzo d'ingresso, oppure assente. Modificarli crea una versione della
  configurazione (R1.1.3) e vale per le aperture successive.
  A ogni apertura la piattaforma piazza sull'exchange, sull'intera posizione, l'ordine di stop loss e, se c'è un
  obiettivo, l'ordine di take profit. Valgono i livelli del piano di uscita dell'agente (R3.1.1); dove mancano, i
  predefiniti del flusso calcolati sul prezzo d'ingresso reale (RF-18.06).
  Uno stop dell'agente più lontano dal prezzo d'ingresso dello stop predefinito si riporta allo stop predefinito, e
  il ciclo lo registra.
  Se l'exchange rifiuta l'ordine di stop loss, la posizione appena aperta si chiude subito e il ciclo ne registra il
  motivo. Se rifiuta solo il take profit, la posizione resta con il suo stop e il rifiuto si registra.
  Quando l'exchange esegue lo stop loss o il take profit, la chiusura è del flusso: entra nello storico delle
  posizioni chiuse con il motivo "stop loss" o "take profit" e con l'esito letto dall'exchange.
  Quando la posizione si chiude, per qualunque motivo, gli ordini di protezione rimasti si annullano.
  Una posizione aperta prima che il flusso avesse lo stop predefinito riceve lo stop loss al ciclo successivo.
  Una chiusura eseguita dall'exchange tra due cicli entra nello storico senza aspettare il ciclo successivo: un
  controllo periodico riconcilia i soli conti con posizioni dei flussi aperte, ogni intervallo di riconciliazione del
  conto, da 1 a 1440 minuti, predefinito 5. Vale per ogni exchange (Bug 778).

  Fuori ambito: lo spostamento dei livelli di una posizione aperta (R3.1.3); lo stop del flusso, che continua a
  chiudere le posizioni (R1.1.5); le notifiche di stop loss e take profit (R3.5.1).

  Contesto:
    Dato che "anna" ha il flusso "alfa" attivo con asset "BTC", stop loss predefinito 5% e nessun take profit predefinito

  Schema dello scenario: Stop loss predefinito all'apertura
    Quando "alfa" apre <direzione> su "BTC" al prezzo d'ingresso 60000 senza piano di uscita
    Allora sull'exchange c'è un ordine di stop loss a <stop> sull'intera posizione di "alfa" su "BTC"
    E sull'exchange non c'è un ordine di take profit per quella posizione

    Esempi:
      | direzione | stop  |
      | long      | 57000 |
      | short     | 63000 |

  Scenario: Take profit predefinito del flusso
    Dato che "alfa" ha take profit predefinito 10%
    Quando "alfa" apre long su "BTC" al prezzo d'ingresso 60000 senza piano di uscita
    Allora sull'exchange c'è un ordine di take profit a 66000 sull'intera posizione di "alfa" su "BTC"

  Scenario: Livelli indicati dall'agente
    Quando "alfa" apre long su "BTC" al prezzo d'ingresso 60000 con obiettivo 63000 e stop 58500
    Allora sull'exchange c'è un ordine di stop loss a 58500 sull'intera posizione di "alfa" su "BTC"
    E sull'exchange c'è un ordine di take profit a 63000 sull'intera posizione di "alfa" su "BTC"

  Scenario: Stop dell'agente oltre lo stop predefinito
    Quando "alfa" apre long su "BTC" al prezzo d'ingresso 60000 con stop 55000
    Allora sull'exchange c'è un ordine di stop loss a 57000 sull'intera posizione di "alfa" su "BTC"
    E il ciclo di "alfa" registra "stop 55000 riportato a 57000: oltre lo stop predefinito del 5%"

  Scenario: Stop loss rifiutato dall'exchange
    Dato che l'exchange rifiuta gli ordini di stop loss con "Trigger rejected"
    Quando "alfa" apre long su "BTC"
    Allora la posizione di "alfa" su "BTC" viene chiusa subito
    E il ciclo di "alfa" registra "posizione BTC chiusa: stop loss non piazzato, Trigger rejected"

  Scenario: Take profit rifiutato dall'exchange
    Dato che l'exchange rifiuta gli ordini di take profit con "Trigger rejected"
    Quando "alfa" apre long su "BTC" al prezzo d'ingresso 60000 con obiettivo 63000
    Allora la posizione di "alfa" su "BTC" resta aperta con lo stop loss a 57000
    E il ciclo di "alfa" registra "take profit non piazzato su BTC, Trigger rejected"

  Schema dello scenario: Chiusura eseguita dall'exchange
    Dato che "alfa" ha una posizione long su "BTC" con stop loss a 57000 e take profit a 63000
    Quando l'exchange esegue l'ordine di <ordine> con PnL <pnl> USDC
    Allora lo storico delle posizioni chiuse di "alfa" contiene "BTC" con motivo "<ordine>" e PnL <pnl> USDC
    E sull'exchange non resta alcun ordine di protezione di "alfa" su "BTC"

    Esempi:
      | ordine      | pnl   |
      | stop loss   | -5,10 |
      | take profit | 4,90  |

  Scenario: La chiusura decisa dall'agente annulla gli ordini di protezione
    Dato che "alfa" ha una posizione long su "BTC" con stop loss a 57000 e take profit a 63000
    Quando l'agente di "alfa" decide di chiudere la posizione su "BTC"
    Allora sull'exchange non resta alcun ordine di protezione di "alfa" su "BTC"

  Scenario: Posizione aperta prima dello stop predefinito
    Dato che "alfa" ha una posizione long su "BTC" con prezzo d'ingresso 60000 e nessun ordine di stop loss sull'exchange
    Quando parte il ciclo successivo di "alfa"
    Allora sull'exchange c'è un ordine di stop loss a 57000 sull'intera posizione di "alfa" su "BTC"

  Scenario: La modifica dei predefiniti vale per le aperture successive
    Dato che "anna" ha impostato lo stop loss predefinito di "alfa" a 3%
    Quando "alfa" apre long su "BTC" al prezzo d'ingresso 60000 senza piano di uscita
    Allora sull'exchange c'è un ordine di stop loss a 58200 sull'intera posizione di "alfa" su "BTC"

  Regola: un controllo periodico riconcilia i conti con posizioni dei flussi aperte, senza aspettare il ciclo (Bug 778)

    Contesto:
      Dato che il flusso "alfa" opera sul conto "principale" con un ciclo ogni 24 ore
      E che "alfa" ha una posizione long su "BLUR" con stop loss sull'exchange

    Scenario: Chiusura per stop registrata entro l'intervallo del conto
      Dato che il conto "principale" non ha un intervallo di riconciliazione impostato
      Quando lo stop loss di "BLUR" si esegue sull'exchange
      E passano 5 minuti senza un ciclo di "alfa"
      Allora lo storico di "alfa" ha la posizione "BLUR" chiusa con il motivo "stop loss" e l'esito letto dall'exchange
      E i soldi di "alfa" includono il risultato della chiusura

    Scenario: Intervallo del conto non ancora trascorso
      Dato che il conto "principale" ha l'intervallo di riconciliazione di 15 minuti
      Quando lo stop loss di "BLUR" si esegue sull'exchange
      E passano 5 minuti senza un ciclo di "alfa"
      Allora il conto "principale" non è stato letto dall'exchange
      E dopo altri 10 minuti lo storico di "alfa" ha la posizione "BLUR" chiusa con il motivo "stop loss"

    Scenario: Conto senza posizioni aperte
      Dato che i flussi del conto "secondario" non hanno posizioni aperte all'ultima lettura
      Quando passano 5 minuti
      Allora il conto "secondario" non è stato letto dall'exchange

    Scenario: Riconciliazione del conto già in corso
      Dato che una riconciliazione del conto "principale" è in corso
      Quando passano 5 minuti
      Allora il controllo periodico non legge il conto "principale"

    Scenario: Il ciclo previsto parte durante il controllo periodico
      Dato che il controllo periodico sta riconciliando il conto "principale"
      Quando arriva l'istante previsto del ciclo di "alfa"
      Allora il ciclo di "alfa" parte e non è saltato

    Scenario: Exchange non disponibile
      Dato che l'exchange del conto "principale" non risponde
      Quando passano 5 minuti
      Allora "alfa" resta attivo
      E al controllo successivo il conto "principale" si legge di nuovo

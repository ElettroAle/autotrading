# language: it
@R1.5.3
Funzionalità: R1.5.3 Decisioni incoerenti con lo stato del flusso
  Come utente
  Voglio che le decisioni incoerenti con lo stato del flusso siano bloccate
  Perché l'agente non agisca su posizioni o capitale che il flusso non ha

  Si bloccano: un'apertura su un asset su cui il flusso ha già una posizione aperta, una chiusura di una posizione
  che il flusso non ha, un'inversione su un asset senza una posizione aperta del flusso (motivo "nessuna posizione da
  invertire", R1.4.10), un'apertura il cui margine supera la liquidità disponibile del flusso dopo le riduzioni
  del rischio. Lo stato del flusso è quello letto all'inizio del ciclo; dentro lo stesso ciclo ogni apertura
  approvata impegna la liquidità per le decisioni successive, nell'ordine delle decisioni. In un ciclo con almeno
  una chiusura approvata il ciclo esegue prima le chiusure, poi rilegge lo stato del flusso e controlla le aperture
  con la liquidità che c'è davvero dopo le chiusure; una chiusura rifiutata o fallita non libera nulla (Bug 782).
  Una decisione bloccata non produce ordini e si registra con il motivo; le altre decisioni del ciclo proseguono.

  Fuori ambito: le decisioni non conformi al formato (R1.4.5), l'esposizione complessiva del flusso.

  Contesto:
    Dato che "anna" ha il flusso "alfa" con asset "BTC, ETH", capitale allocato 1000 USDC e liquidità disponibile 40 USDC
    E che il flusso "alfa" ha una posizione long aperta su "BTC"

  Scenario: Apertura su un asset con posizione già aperta
    Dato che l'agente decide di aprire short su "BTC"
    Quando il rischio controlla la decisione
    Allora la decisione su "BTC" è bloccata con il motivo "posizione già aperta su BTC"
    E il ciclo non invia ordini su "BTC"

  Scenario: Chiusura di una posizione inesistente
    Dato che l'agente decide di chiudere su "ETH"
    Quando il rischio controlla la decisione
    Allora la decisione su "ETH" è bloccata con il motivo "nessuna posizione aperta su ETH"

  Scenario: Liquidità del flusso insufficiente
    Dato che l'agente decide di aprire long su "ETH" con un margine di 50 USDC dopo le riduzioni del rischio
    Quando il rischio controlla la decisione
    Allora la decisione su "ETH" è bloccata con il motivo "liquidità del flusso insufficiente: 40 USDC"

  Scenario: Le aperture dello stesso ciclo impegnano la liquidità
    Dato che l'agente decide di aprire long su "ETH" con un margine di 30 USDC dopo le riduzioni del rischio
    E che l'agente decide di aprire long su "SOL" con un margine di 30 USDC dopo le riduzioni del rischio
    Quando il rischio controlla le decisioni
    Allora l'apertura eseguita su "ETH" ha valore 30 USDC
    E la decisione su "SOL" è bloccata con il motivo "liquidità del flusso insufficiente: 10 USDC"

  Scenario: Le altre decisioni proseguono
    Dato che l'agente decide di aprire short su "BTC" e di mantenere su "ETH"
    Quando il rischio controlla le decisioni
    Allora la decisione su "BTC" è bloccata
    E la decisione su "ETH" è registrata come mantieni

  Regola: in un ciclo con chiusure le aperture si controllano dopo le chiusure, con la liquidità riletta (Bug 782)

    Contesto:
      Dato che il flusso "alfa" ha liquidità disponibile 1000
      E che "alfa" ha una posizione long su "NEAR" la cui chiusura libera 1400

    Scenario: Rotazione nello stesso ciclo
      Quando l'agente di "alfa" decide nello stesso ciclo di chiudere "NEAR" e di aprire "SOL" con margine 1500
      Allora la chiusura di "NEAR" è eseguita prima del controllo dell'apertura di "SOL"
      E l'apertura di "SOL" è approvata ed eseguita nello stesso ciclo

    Scenario: L'ordine delle decisioni nella risposta dell'agente non conta
      Quando l'agente di "alfa" decide prima di aprire "SOL" con margine 1500 e poi di chiudere "NEAR"
      Allora la chiusura di "NEAR" è eseguita prima del controllo dell'apertura di "SOL"
      E l'apertura di "SOL" è approvata ed eseguita nello stesso ciclo

    Scenario: Liquidità insufficiente anche dopo la chiusura
      Quando l'agente di "alfa" decide nello stesso ciclo di chiudere "NEAR" e di aprire "SOL" con margine 3000
      Allora la chiusura di "NEAR" è eseguita
      E l'apertura di "SOL" è bloccata con il motivo "liquidità del flusso insufficiente" e la liquidità residua 2400

    Scenario: Chiusura rifiutata dall'exchange
      Dato che l'exchange rifiuta la chiusura di "NEAR"
      Quando l'agente di "alfa" decide nello stesso ciclo di chiudere "NEAR" e di aprire "SOL" con margine 1500
      Allora l'apertura di "SOL" è bloccata con il motivo "liquidità del flusso insufficiente" e la liquidità residua 1000
      E il ciclo registra la chiusura rifiutata e prosegue

    Scenario: Due aperture dopo una chiusura
      Quando l'agente di "alfa" decide nello stesso ciclo di chiudere "NEAR", di aprire "SOL" con margine 1500 e di aprire "ETH" con margine 1500
      Allora l'apertura di "SOL" è approvata ed eseguita
      E l'apertura di "ETH" è bloccata con il motivo "liquidità del flusso insufficiente" e la liquidità residua 900

    Scenario: Ciclo senza chiusure
      Quando l'agente di "alfa" decide di aprire "SOL" con margine 1500
      Allora l'apertura di "SOL" è bloccata con il motivo "liquidità del flusso insufficiente" e la liquidità residua 1000

    Scenario: Registrazione del ciclo
      Quando l'agente di "alfa" decide nello stesso ciclo di chiudere "NEAR" e di aprire "SOL" con margine 1500
      Allora la registrazione del ciclo riporta la chiusura di "NEAR" eseguita prima dell'apertura di "SOL"
      E riporta la liquidità con cui l'apertura di "SOL" è stata controllata: 2400

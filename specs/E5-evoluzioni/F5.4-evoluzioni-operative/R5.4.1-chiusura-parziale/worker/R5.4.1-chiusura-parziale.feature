# language: it
@R5.4.1
Funzionalità: R5.4.1 Chiusura parziale
  Come utente
  Voglio che una posizione si possa chiudere in parte
  Perché si incassa una parte del guadagno lasciando correre il resto

  Nella decisione di chiusura l'agente può indicare la percentuale della posizione da chiudere, da 1 a 100
  (100, o nessuna percentuale, è la chiusura totale di oggi). Anche il comando manuale di chiusura accetta una
  percentuale. Una chiusura parziale sotto l'importo minimo dell'exchange non si esegue, come ogni ordine sotto
  il minimo; una che lascerebbe un residuo sotto il minimo chiude tutto. Il PnL della parte chiusa è realizzato e
  la posizione restante conserva prezzo di apertura, stop loss e take profit, con quantità ridotta (RF-17.08).

  Impostazione del flusso: chiusura parziale, opzione spenta per impostazione predefinita e per i flussi esistenti.
  Con l'opzione spenta l'agente non può chiudere in parte; il comando manuale accetta sempre la percentuale.
  L'opzione si imposta nel modulo del flusso della dashboard, dall'API e dagli strumenti MCP, come «porta al minimo».

  Contesto:
    Dato che il flusso "alfa" ha una posizione long di 0,1 "BTC" aperta a 60000
    E che "alfa" ha la chiusura parziale attiva

  Scenario: Chiusura del 40%
    Quando l'agente decide di chiudere il 40% della posizione su "BTC" con il prezzo a 62000
    Allora sono chiusi 0,04 "BTC" con PnL realizzato lordo di 80 USDC, meno le commissioni
    E resta aperta una posizione di 0,06 "BTC" a 60000

  Scenario: Percentuale non valida
    Quando l'agente decide di chiudere il 150% della posizione
    Allora la decisione è non conforme con il motivo "percentuale di chiusura da 1 a 100"

  Scenario: Residuo sotto il minimo
    Dato che il residuo dopo la chiusura del 95% sarebbe sotto l'importo minimo dell'exchange
    Quando l'agente decide di chiudere il 95%
    Allora la posizione è chiusa tutta e il ciclo registra il motivo

  Scenario: Chiusura parziale con l'opzione spenta
    Dato che "alfa" ha la chiusura parziale spenta
    Quando l'agente decide di chiudere il 40% della posizione su "BTC"
    Allora la decisione è non conforme con il motivo "chiusura parziale non attiva nel flusso"
    E resta aperta una posizione di 0,1 "BTC" a 60000

  Scenario: Il resto di una chiusura parziale a limite va a mercato per la sola parte chiesta
    Dato che il flusso "alfa" esegue a limite con la chiusura parziale attiva e ha un long di 10 ETH
    E che sul book c'è la chiusura a limite del 30%, 3 ETH, di cui l'exchange ha eseguito 1 ETH
    Quando l'ordine scade
    Allora va a mercato la chiusura di 2 ETH
    E la posizione resta aperta con 7 ETH e le sue protezioni

  Scenario: Una chiusura parziale a limite eseguita sul book lascia aperta la posizione
    Dato che il flusso "alfa" esegue a limite con la chiusura parziale attiva e ha un long di 10 ETH
    E che sul book c'è la chiusura a limite del 30%, 3 ETH
    Quando l'exchange esegue tutta la chiusura
    Allora la posizione resta aperta con 7 ETH e le sue protezioni
    E nello storico delle posizioni chiuse non entra nulla

  Scenario: Alla scadenza il resto della posizione varrebbe meno del minimo dell'exchange
    Dato che il flusso "alfa" esegue a limite con la chiusura parziale attiva e ha un long di 10 ETH
    E che sul book c'è la chiusura a limite del 30%, 3 ETH, di cui l'exchange ha eseguito 1 ETH
    E che 7 ETH varrebbero ora meno dell'importo minimo dell'exchange
    Quando l'ordine scade
    Allora va a mercato la chiusura di 9 ETH
    E la posizione è chiusa ed entra nello storico

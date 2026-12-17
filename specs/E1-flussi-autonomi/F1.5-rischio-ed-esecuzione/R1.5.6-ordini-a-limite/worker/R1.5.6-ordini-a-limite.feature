# language: it
@R1.5.6
Funzionalità: R1.5.6 Ordini a limite per le aperture e le chiusure di un flusso
  Come utente
  Voglio che un flusso possa inviare a limite le aperture e le chiusure decise dall'agente
  Perché pago meno a ogni operazione

  Il flusso ha una scelta di esecuzione: «a mercato» (predefinita, come oggi) oppure «a limite». A limite, ogni
  apertura e ogni chiusura decisa dall'agente si mette al miglior prezzo del proprio lato del libro ordini (il
  miglior prezzo in acquisto per un acquisto, il miglior prezzo in vendita per una vendita) e resta in attesa a quel
  prezzo: non insegue il libro. Allo scadere del tempo di attesa del flusso l'ordine si annulla e la parte non
  eseguita va a mercato. Stop loss, take profit, stop che segue il prezzo, chiusure a mano, chiusure di emergenza e
  incassi restano a mercato. Il tempo di attesa non supera l'intervallo del ciclo.

  Contesto:
    Dato che "anna" ha un flusso "Alfa" attivo con ciclo di 1440 minuti, capitale 1000 USDC e stop predefinito 10%
    E che il miglior prezzo in acquisto di BTC è 90000 USDC e il miglior prezzo in vendita è 90010 USDC

  Scenario: Apertura long messa al miglior prezzo in acquisto
    Dato che "Alfa" ha esecuzione "a limite" con tempo di attesa 240 minuti
    Quando un ciclo di "Alfa" approva un'apertura long di BTC di 200 USDC di valore
    Allora sull'exchange c'è un ordine di acquisto a limite di BTC al prezzo 90000 USDC
    E l'ordine accetta l'esecuzione solo da chi offre liquidità
    E il ciclo termina con l'ordine "in attesa" e la scadenza a 240 minuti dall'invio

  Scenario: Apertura short messa al miglior prezzo in vendita
    Dato che "Alfa" ha esecuzione "a limite" con tempo di attesa 240 minuti
    Quando un ciclo di "Alfa" approva un'apertura short di BTC di 200 USDC di valore
    Allora sull'exchange c'è un ordine di vendita a limite di BTC al prezzo 90010 USDC

  Scenario: L'exchange rifiuta l'ordine perché il prezzo incrocerebbe il libro
    Dato che "Alfa" ha esecuzione "a limite"
    E che il libro si sposta tra la lettura e l'invio
    Quando l'exchange rifiuta l'ordine a limite
    Allora l'ordine è rimesso una volta al miglior prezzo del proprio lato riletto
    E un secondo rifiuto è registrato come esito dell'ordine, senza ordine a mercato

  Scenario: Le chiusure di protezione restano a mercato
    Dato che "Alfa" ha esecuzione "a limite" e un long di BTC
    Quando lo stop che segue il prezzo decide di chiudere la posizione
    Allora la posizione è chiusa a mercato

  Scenario: Un flusso a mercato non cambia
    Dato che "Alfa" ha esecuzione "a mercato"
    Quando un ciclo di "Alfa" approva un'apertura long di BTC
    Allora l'ordine è inviato a mercato ed eseguito dentro il ciclo

  Scenario: Ordine eseguito per intero prima della scadenza
    Dato che "Alfa" ha un'apertura long di BTC in attesa
    Quando l'exchange esegue l'ordine per intero
    Allora l'ordine è registrato con prezzo, quantità e commissioni letti dall'exchange
    E la posizione porta stop loss e take profit del piano sulla quantità eseguita
    E "anna" riceve la notifica dell'apertura

  Scenario: Protezione alla prima esecuzione parziale
    Dato che "Alfa" ha un'apertura long di 0,002 BTC in attesa con stop a 81000 USDC
    Quando l'exchange esegue 0,001 BTC dell'ordine
    Allora la posizione porta uno stop loss a 81000 USDC su 0,001 BTC
    Quando l'exchange esegue il resto dell'ordine
    Allora lo stop loss copre 0,002 BTC

  Scenario: Alla scadenza il resto va a mercato
    Dato che "Alfa" ha un'apertura long di 0,002 BTC in attesa
    E che l'exchange ne ha eseguito 0,001 BTC
    Quando passa il tempo di attesa
    Allora l'ordine a limite è annullato
    E un ordine a mercato compra 0,001 BTC
    E lo stop loss copre l'intera posizione

  Scenario: Alla scadenza un ordine mai eseguito va a mercato per intero
    Dato che "Alfa" ha un'apertura long di 0,002 BTC in attesa mai eseguita
    Quando passa il tempo di attesa
    Allora l'ordine a limite è annullato
    E un ordine a mercato compra 0,002 BTC

  Scenario: Resto di un'apertura sotto il minimo dell'exchange
    Dato che "Alfa" ha un'apertura long in attesa il cui resto vale meno del minimo dell'exchange
    Quando passa il tempo di attesa
    Allora l'ordine a limite è annullato
    E nessun ordine a mercato è inviato
    E la posizione resta della quantità eseguita

  Scenario: Chiusura a limite
    Dato che "Alfa" ha esecuzione "a limite" e un long di 0,002 BTC con stop loss sull'exchange
    Quando un ciclo di "Alfa" approva la chiusura di BTC
    Allora sull'exchange c'è un ordine di vendita a limite di 0,002 BTC al prezzo 90010 USDC che può solo ridurre la posizione
    E lo stop loss resta sull'exchange finché la posizione non è chiusa per intero
    Quando l'exchange esegue l'ordine per intero
    Allora la chiusura è registrata con l'esito letto dall'exchange
    E nessuna protezione resta sull'exchange

  Scenario: Chiusura non eseguita alla scadenza
    Dato che "Alfa" ha una chiusura di un long di 0,002 BTC in attesa, eseguita per 0,001 BTC
    Quando passa il tempo di attesa
    Allora l'ordine a limite è annullato
    E un ordine a mercato chiude il resto della posizione, qualunque sia il suo valore

  Scenario: Lo stop loss scatta mentre la chiusura è in attesa
    Dato che "Alfa" ha una chiusura di un long di BTC in attesa
    Quando lo stop loss della posizione la chiude per intero
    Allora l'ordine a limite è annullato
    E la chiusura è registrata come chiusura per stop loss

  Scenario: Inversione a limite
    Dato che "Alfa" ha esecuzione "a limite" e un long di BTC
    Quando un ciclo di "Alfa" approva l'inversione di BTC
    Allora la chiusura del long è messa a limite
    E l'apertura dello short è messa a limite solo quando la chiusura è eseguita per intero
    E l'apertura scade allo stesso momento della chiusura
    E se alla scadenza la chiusura non è completa, il resto si chiude a mercato e lo short si apre a mercato

  Scenario: Un ciclo non trova ordini in attesa del proprio flusso
    Dato che "Alfa" ha un'apertura di BTC in attesa
    Quando parte un ciclo di "Alfa", pianificato o a richiesta
    Allora prima della raccolta dei dati ogni ordine in attesa di "Alfa" è concluso come alla scadenza
    E l'agente decide su posizioni senza ordini in attesa

  Scenario: La notifica racconta come è stato eseguito l'ordine
    Dato che "Alfa" ha un'apertura long di 0,002 BTC conclusa con 0,001 BTC a limite e 0,001 BTC a mercato
    Quando l'ordine si conclude
    Allora la notifica dell'apertura riporta il prezzo medio, la quantità eseguita a limite e quella a mercato

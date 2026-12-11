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

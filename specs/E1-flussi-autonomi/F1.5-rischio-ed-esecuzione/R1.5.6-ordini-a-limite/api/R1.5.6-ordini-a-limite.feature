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

  Scenario: Un flusso nasce con esecuzione a mercato
    Quando "anna" crea un flusso senza indicare l'esecuzione
    Allora l'esecuzione del flusso è "a mercato"
    E il tempo di attesa non ha valore

  Scenario: Esecuzione a limite con il tempo di attesa predefinito
    Quando "anna" imposta l'esecuzione di "Alfa" a "a limite" senza indicare il tempo di attesa
    Allora il tempo di attesa di "Alfa" è 240 minuti

  Scenario: Il tempo di attesa predefinito non supera l'intervallo del ciclo
    Dato che "anna" ha un flusso "Beta" con ciclo di 60 minuti
    Quando "anna" imposta l'esecuzione di "Beta" a "a limite" senza indicare il tempo di attesa
    Allora il tempo di attesa di "Beta" è 60 minuti

  Schema dello scenario: Tempo di attesa non ammesso
    Quando "anna" imposta l'esecuzione di "Alfa" a "a limite" con tempo di attesa <minuti> minuti
    Allora la modifica è rifiutata con il motivo "<motivo>"

    Esempi:
      | minuti | motivo                                                            |
      | 0      | il tempo di attesa è di almeno 1 minuto                           |
      | 1441   | il tempo di attesa non supera l'intervallo del ciclo: 1440 minuti |

  Scenario: Intervallo del ciclo ridotto sotto il tempo di attesa
    Dato che "Alfa" ha esecuzione "a limite" con tempo di attesa 240 minuti
    Quando "anna" porta il ciclo di "Alfa" a 60 minuti senza cambiare il tempo di attesa
    Allora la modifica è rifiutata con il motivo "il tempo di attesa non supera l'intervallo del ciclo: 60 minuti"

  Scenario: Il margine di un'apertura in attesa è impegnato
    Dato che "Alfa" ha un'apertura in attesa con margine 100 USDC, mai eseguita
    Quando si legge lo stato di "Alfa"
    Allora la liquidità disponibile è 900 USDC
    E i limiti di esposizione del flusso contano l'apertura in attesa come una posizione aperta

  Scenario: Gli ordini in attesa nello stato del flusso
    Dato che "Alfa" ha un'apertura long di 0,002 BTC in attesa a 90000 USDC, eseguita per 0,001 BTC
    Quando "anna" legge lo stato di "Alfa"
    Allora lo stato elenca l'ordine in attesa con asset, lato, apertura o chiusura, prezzo, quantità, quantità eseguita e scadenza

  Schema dello scenario: Ordini in attesa annullati quando il flusso si ferma
    Dato che "Alfa" ha un'apertura di BTC in attesa eseguita in parte
    Quando <evento>
    Allora l'ordine a limite è annullato senza ordine a mercato per il resto
    E la parte eseguita segue la sorte delle posizioni del flusso in quell'evento

    Esempi:
      | evento                                         |
      | "anna" ferma il flusso                         |
      | "anna" mette in pausa il flusso                |
      | "anna" archivia il flusso                      |
      | "anna" chiude a mano la posizione di BTC       |
      | scatta la chiusura di emergenza del conto      |
      | le aperture del flusso sono sospese per perdita |

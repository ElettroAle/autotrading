# language: it
@R1.3.3
Funzionalità: R1.3.3 Fonte indicatori tecnici
  Come utente
  Voglio che l'agente riceva prezzo e indicatori tecnici di ogni asset su due timeframe
  Perché valuti tendenza e momento del mercato sul breve e sul lungo periodo

  Per ogni asset la fonte fornisce prezzo corrente, mid price, open interest e funding rate correnti, e su due
  timeframe le medie mobili esponenziale e semplice e l'RSI ai periodi scelti nel flusso (predefiniti: medie a 20 e
  50 periodi, RSI a 7 e a 14 periodi, R5.1.6), il MACD e il volume.
  Il timeframe breve è l'intervallo di ciclo del flusso, o l'intervallo di candela più fine sotto di esso che
  l'exchange offre; il timeframe lungo è di 4 ore.
  Ogni indicatore si fornisce come valore corrente e come serie degli ultimi valori, 10 per impostazione
  predefinita. I valori si calcolano sui dati di mercato pubblici della rete reale dell'exchange, anche per un conto
  della rete di test (R2.3.11).
  Parametri per flusso: lunghezza della serie, da 1 a 50, predefinito 10; periodi delle medie e dell'RSI; a scelta
  volume relativo, livelli di Fibonacci, angoli di Gann, ciclo dominante e tendenza su più giorni (R5.1.4, R5.1.6).
  Le letture di mercato di un asset (le candele scelte dal flusso e i valori correnti) partono insieme, perché la
  fonte risponda entro l'attesa del ciclo anche sui flussi con molti asset (Bug 796).

  Fuori ambito: i parametri del MACD e la scelta dei timeframe.

  Contesto:
    Dato che "anna" ha il flusso "alfa" con asset "BTC", intervallo di ciclo di 15 minuti e la fonte "indicatori" attiva

  Schema dello scenario: Lunghezza della serie fuori dall'intervallo
    Quando "anna" imposta sul flusso "alfa" la fonte "indicatori" con lunghezza serie <valore>
    Allora la modifica è rifiutata con il motivo "parametro fuori dai valori ammessi: lunghezza serie, da 1 a 50"

    Esempi:
      | valore |
      | 0      |
      | 51     |

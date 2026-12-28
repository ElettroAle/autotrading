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

  Scenario: Indicatori sul timeframe breve
    Quando il flusso "alfa" esegue un ciclo
    Allora il contesto contiene per "BTC" sul timeframe di 15 minuti i valori correnti e le serie di 10 valori di:
      | indicatore |
      | EMA20      |
      | MA20       |
      | MACD       |
      | RSI7       |
      | RSI14      |
      | volume     |

  Scenario: Indicatori sul timeframe lungo
    Quando il flusso "alfa" esegue un ciclo
    Allora il contesto contiene per "BTC" sul timeframe di 4 ore i valori correnti e le serie di 10 valori di:
      | indicatore |
      | EMA20      |
      | EMA50      |
      | MA20       |
      | MA50       |
      | MACD       |
      | RSI7       |
      | RSI14      |
      | volume     |

  Scenario: Valori correnti di mercato
    Quando il flusso "alfa" esegue un ciclo
    Allora il contesto contiene per "BTC" prezzo corrente, mid price, open interest e funding rate

  Scenario: Valori calcolati sui prezzi dell'exchange
    Dato che l'exchange del conto riporta per "BTC" le chiusure a 15 minuti di una serie nota
    Quando il flusso "alfa" esegue un ciclo
    Allora il valore corrente di EMA20 per "BTC" sul timeframe di 15 minuti coincide con quello calcolato sulla serie nota

  Scenario: Lunghezza della serie configurata
    Dato che il flusso "alfa" ha la lunghezza della serie degli indicatori a 20
    Quando il flusso "alfa" esegue un ciclo
    Allora le serie degli indicatori per "BTC" hanno 20 valori

  Scenario: Le letture di mercato di un asset partono insieme
    Dato un flusso con la fonte indicatori attiva, il trend su più giorni e i dati di regime a ore scelti
    Quando la fonte indicatori legge un asset
    Allora le candele del timeframe breve, del timeframe lungo, giornaliere e orarie e i valori correnti dell'asset sono chiesti in un solo gruppo di letture parallele
    E i valori che l'agente riceve sono gli stessi che riceveva con le letture in sequenza

  Scenario: Le letture che il flusso non ha scelto non si chiedono
    Dato un flusso con la fonte indicatori attiva, senza trend su più giorni e senza dati di regime a ore
    Quando la fonte indicatori legge un asset
    Allora il gruppo di letture parallele contiene solo le candele del timeframe breve, quelle del timeframe lungo e i valori correnti

  Scenario: Una lettura rifiutata lascia la fonte assente come prima
    Dato un flusso con la fonte indicatori attiva
    E l'exchange rifiuta la lettura delle candele del timeframe lungo
    Quando la fonte indicatori legge un asset
    Allora la lettura fallisce con «fonte non raggiungibile: dati di mercato di Hyperliquid»

  Scenario: Un asset senza storia sufficiente dichiara i valori mancanti come prima
    Dato un flusso con la fonte indicatori attiva e i dati di regime a 336 ore
    E l'exchange ha solo 100 candele orarie dell'asset
    Quando la fonte indicatori legge un asset
    Allora la variazione a 336 ore è dichiarata tra i dati mancanti
    E gli altri valori arrivano

  Regola: la fonte indicatori resta presente quando più flussi leggono i dati di mercato nello stesso minuto

    Scenario: cicli concorrenti di più flussi sugli stessi asset
      Dati sette flussi con la fonte indicatori i cui cicli partono nello stesso minuto
      E 34 asset in comune fra cinque di loro
      Quando i cicli raccolgono i dati delle fonti
      Allora ogni ciclo riceve la fonte indicatori per tutti i suoi asset
      E le candele di un asset, di un intervallo e di una serie si chiedono a Hyperliquid una volta sola

    Scenario: candele rilette quando chiude una nuova candela
      Dato un ciclo che ha letto le candele orarie di BTC alle 11:49
      Quando un altro ciclo le chiede alle 12:03
      Allora le candele si chiedono di nuovo a Hyperliquid
      E comprendono la candela chiusa alle 12:00

    Scenario: Hyperliquid irraggiungibile
      Dato Hyperliquid che rifiuta la lettura delle candele
      Quando il ciclo raccoglie i dati delle fonti
      Allora la fonte indicatori risulta assente con il motivo «fonte non raggiungibile: dati di mercato di Hyperliquid»
      E il ciclo successivo chiede di nuovo le candele a Hyperliquid

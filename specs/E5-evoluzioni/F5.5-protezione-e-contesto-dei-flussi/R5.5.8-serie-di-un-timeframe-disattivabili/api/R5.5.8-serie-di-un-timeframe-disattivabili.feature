# language: it
@R5.5.8
Funzionalità: R5.5.8 Serie di un timeframe disattivabili nella fonte indicatori
  Come utente
  Voglio spegnere nella fonte indicatori le serie del timeframe breve o del timeframe lungo
  Perché un flusso con molti asset chieda all'exchange solo i dati che la sua strategia usa

  La fonte indicatori ha due parametri, «serie_breve» e «serie_lungo», che valgono 0 oppure 1; predefinito 1, cioè
  come prima. Con 0 le candele di quel timeframe non si chiedono all'exchange e l'agente non riceve alcun valore di
  quel timeframe (serie, ultimi valori, indicatori estesi, chiusure). Trend su più giorni, dati di regime e valori
  correnti non dipendono da questi parametri. I valori correnti di tutti gli asset si chiedono all'exchange una sola
  volta per raccolta. Hyperliquid ammette un numero limitato di richieste al minuto per indirizzo: un flusso con 34
  asset che legge tutte le serie lo supera.

  Scenario: Valore non ammesso
    Quando l'utente configura la fonte indicatori di un flusso con «serie_breve» a 2
    Allora la configurazione è rifiutata con «serie_breve vale 0 oppure 1»

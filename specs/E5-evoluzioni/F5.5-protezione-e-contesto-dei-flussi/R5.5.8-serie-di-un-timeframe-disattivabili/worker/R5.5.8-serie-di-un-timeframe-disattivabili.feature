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

  Scenario: Predefinito come prima
    Dato un flusso con la fonte indicatori attiva senza i parametri «serie_breve» e «serie_lungo»
    Quando la fonte indicatori legge un asset
    Allora l'agente riceve i valori del timeframe breve e del timeframe lungo

  Scenario: Serie del timeframe breve spenta
    Dato un flusso con la fonte indicatori attiva e «serie_breve» a 0
    Quando la fonte indicatori legge un asset
    Allora le candele del timeframe breve non sono chieste all'exchange
    E l'agente non riceve alcun valore che comincia con «breve.»
    E l'agente riceve i valori del timeframe lungo e i valori correnti

  Scenario: Serie del timeframe lungo spenta
    Dato un flusso con la fonte indicatori attiva, «serie_lungo» a 0 e un indicatore esteso scelto
    Quando la fonte indicatori legge un asset
    Allora le candele del timeframe lungo non sono chieste all'exchange
    E l'agente non riceve alcun valore che comincia con «lungo.»
    E l'agente riceve i valori del timeframe breve e i valori correnti

  Scenario: Solo i dati di regime
    Dato un flusso con la fonte indicatori attiva, «serie_breve» a 0, «serie_lungo» a 0 e «variazione_ore» 336
    Quando la fonte indicatori legge un asset
    Allora all'exchange sono chieste solo le candele orarie e i valori correnti
    E l'agente riceve prezzo, mid_price, open_interest, funding_rate e «tendenza.variazione_336h»
    E l'istante di riferimento del dato è la chiusura dell'ultima candela oraria

  Scenario: Nessuna candela da leggere
    Dato un flusso con la fonte indicatori attiva, «serie_breve» a 0, «serie_lungo» a 0, senza trend su più giorni e senza dati di regime a ore
    Quando la fonte indicatori legge un asset
    Allora all'exchange sono chiesti solo i valori correnti
    E l'istante di riferimento del dato è l'istante della raccolta

  Scenario: Chiusure solo del timeframe acceso
    Dato un flusso con la fonte indicatori attiva, «serie_chiusure» a 1 e «serie_breve» a 0
    Quando la fonte indicatori legge un asset
    Allora l'agente riceve «lungo.chiusura.serie» e non «breve.chiusura.serie»

  Scenario: Valori correnti chiesti una sola volta per raccolta
    Dato un flusso con 34 asset e la fonte indicatori attiva
    Quando la fonte indicatori legge tutti gli asset del flusso
    Allora i valori correnti sono chiesti all'exchange una sola volta

  Scenario: Valori correnti riletti dopo la scadenza
    Dato che i valori correnti sono stati letti dall'exchange
    Quando passano più di 30 secondi e la fonte indicatori legge un asset
    Allora i valori correnti sono chiesti di nuovo all'exchange

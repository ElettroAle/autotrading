# language: it
@R6.3.4
Funzionalità: R6.3.4 Ordini a limite sul conto simulato
  Come utente
  Voglio che il conto simulato esegua un ordine a limite solo quando il mercato vero lo avrebbe eseguito
  Perché il risultato di un flusso a limite sul simulato dica ciò che accadrebbe sul mercato vero

  Un ordine a limite sul conto simulato resta in attesa al suo prezzo. Si esegue per intero, al suo prezzo, quando
  uno scambio reale dell'asset avviene oltre quel prezzo: sotto il prezzo per un acquisto, sopra per una vendita. Uno
  scambio esattamente al prezzo non basta: sul mercato vero l'ordine sarebbe in coda dietro gli altri. Paga la
  commissione di chi offre liquidità. Il mercato è quello pubblico di Hyperliquid mainnet, in sola lettura.

  Contesto:
    Dato che "anna" ha registrato un conto "simulato" con saldo virtuale 1000 USDC
    E che il miglior prezzo in acquisto reale di BTC è 90000 USDC e il miglior prezzo in vendita è 90010 USDC

  Scenario: Un acquisto a limite resta in attesa
    Quando un ordine di acquisto a limite di 0,002 BTC a 90000 USDC è messo sul conto simulato
    Allora l'ordine è in attesa con quantità eseguita 0
    E il margine dell'ordine non è più disponibile

  Scenario: Eseguito quando uno scambio reale scende sotto il prezzo
    Dato un ordine di acquisto a limite di 0,002 BTC a 90000 USDC in attesa sul conto simulato
    Quando sul mercato reale avviene uno scambio di BTC a 89990 USDC
    Allora l'ordine è eseguito per 0,002 BTC al prezzo 90000 USDC
    E la commissione è quella di chi offre liquidità sul valore eseguito

  Scenario: Uno scambio esattamente al prezzo non esegue
    Dato un ordine di acquisto a limite di 0,002 BTC a 90000 USDC in attesa sul conto simulato
    Quando sul mercato reale avviene uno scambio di BTC a 90000 USDC
    Allora l'ordine resta in attesa

  Scenario: Una vendita a limite si esegue quando uno scambio reale sale sopra il prezzo
    Dato un ordine di vendita a limite di 0,002 BTC a 90010 USDC in attesa sul conto simulato
    Quando sul mercato reale avviene uno scambio di BTC a 90020 USDC
    Allora l'ordine è eseguito per 0,002 BTC al prezzo 90010 USDC

  Scenario: Solo gli scambi successivi all'invio contano
    Dato che sul mercato reale è avvenuto uno scambio di BTC a 89900 USDC
    Quando subito dopo un ordine di acquisto a limite a 90000 USDC è messo sul conto simulato
    Allora l'ordine resta in attesa

  Scenario: Un ordine che incrocerebbe il libro è rifiutato
    Quando un ordine di acquisto a limite di BTC a 90010 USDC è messo sul conto simulato
    Allora l'ordine è rifiutato come sul mercato vero, perché sarebbe eseguito subito

  Scenario: Un ordine annullato non si esegue più
    Dato un ordine di acquisto a limite a 90000 USDC in attesa sul conto simulato
    Quando l'ordine è annullato
    E sul mercato reale avviene uno scambio di BTC a 89000 USDC
    Allora l'ordine non è eseguito
    E il suo margine torna disponibile

  Scenario: Un ordine a limite di chiusura non apre il lato opposto
    Dato che "anna" ha un long di 0,002 BTC sul conto simulato
    E un ordine di vendita a limite di 0,002 BTC che può solo ridurre la posizione, in attesa
    Quando lo stop loss chiude la posizione
    Allora l'ordine a limite è annullato

  Scenario: Mercato reale non leggibile
    Dato un ordine a limite in attesa sul conto simulato
    Quando gli scambi reali dell'asset non si riescono a leggere
    Allora l'ordine resta in attesa e la lettura riprende al giro successivo dallo stesso istante

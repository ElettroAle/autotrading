# language: it
@R6.3.3
Funzionalità: R6.3.3 Prezzo di esecuzione del conto simulato dal libro ordini reale
  Come utente
  Voglio che un ordine sul conto simulato sia eseguito al prezzo che troverebbe sul libro ordini reale
  Perché il risultato di un flusso sul simulato dica ciò che accadrebbe sul mercato vero

  Un ordine a mercato sul conto simulato si esegue al prezzo medio dei livelli del libro ordini reale che lo
  riempirebbero: i livelli in vendita per un acquisto, quelli in acquisto per una vendita, dal migliore in poi. Il
  libro è quello pubblico di Hyperliquid mainnet, letto in sola lettura al momento dell'ordine. Lo slippage
  configurabile dell'installazione (R6.3.2) resta per ciò che il libro non copre: la parte di un ordine più grande
  dei livelli letti, un mercato letto senza libro (replay, R4.2.3) e le chiusure per stop loss e take profit. Il
  prezzo non supera mai lo scostamento massimo che l'ordine accetta. Commissioni e regole del mercato non cambiano.

  Contesto:
    Dato che "anna" ha registrato un conto "simulato" con saldo virtuale 1000 USDC
    E che lo slippage dell'installazione per il simulato è 0,1%
    E che il prezzo reale di BTC è 90000 USDC

  Scenario: Acquisto al prezzo medio dei livelli in vendita
    Dato che il libro ordini reale di BTC offre in vendita 0,001 BTC a 90000 USDC e 0,002 BTC a 90030 USDC
    Quando un ordine di acquisto di 0,003 BTC è eseguito sul conto simulato
    Allora il prezzo di esecuzione è 90020 USDC
    E la commissione è calcolata sul valore eseguito a quel prezzo

  Scenario: Vendita al prezzo medio dei livelli in acquisto
    Dato che "anna" ha un long di 0,003 BTC sul conto simulato
    E che il libro ordini reale di BTC offre in acquisto 0,002 BTC a 89990 USDC e 0,002 BTC a 89960 USDC
    Quando la posizione è chiusa a mercato
    Allora il prezzo di esecuzione è 89980 USDC

  Scenario: Ordine più grande dei livelli letti
    Dato che il libro ordini reale di BTC offre in vendita solo 0,001 BTC a 90000 USDC
    Quando un ordine di acquisto di 0,002 BTC è eseguito sul conto simulato
    Allora la parte oltre i livelli letti è eseguita all'ultimo livello mosso dello slippage dell'installazione
    E il prezzo di esecuzione è 90045 USDC

  Scenario: Mai oltre lo scostamento che l'ordine accetta
    Dato che il libro ordini reale di BTC offre in vendita 0,003 BTC a 99000 USDC
    Quando un ordine di acquisto di 0,003 BTC con scostamento massimo 5% è eseguito sul conto simulato
    Allora il prezzo di esecuzione è 94500 USDC

  Scenario: Mercato letto senza libro
    Dato che il mercato di BTC è letto senza libro ordini
    Quando un ordine di acquisto di 0,003 BTC è eseguito sul conto simulato
    Allora il prezzo di esecuzione è 90090 USDC

  Scenario: Stop loss con lo slippage dell'installazione
    Dato che "anna" ha un long di 0,003 BTC sul conto simulato con stop loss a 88000 USDC
    Quando il prezzo reale di BTC scende a 88000 USDC
    Allora la posizione si chiude a 87912 USDC

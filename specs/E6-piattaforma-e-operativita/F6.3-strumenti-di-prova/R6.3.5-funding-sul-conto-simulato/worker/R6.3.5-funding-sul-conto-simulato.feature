# language: it
@R6.3.5
Funzionalità: R6.3.5 Funding sul conto simulato
  Come utente
  Voglio che il conto simulato paghi e incassi il funding delle posizioni aperte come il mercato vero
  Perché il risultato di un flusso tenuto per giorni sul simulato dica ciò che accadrebbe sul mercato vero

  Ogni ora il mercato vero regola il funding dei perpetui: chi è dalla parte del tasso paga, l'altra parte incassa.
  Il conto simulato applica a ogni posizione aperta allo scoccare dell'ora il tasso reale di quell'ora dell'asset,
  letto dai dati pubblici del mercato vero, sul valore della posizione al prezzo di quell'ora. Il pagamento muove il
  saldo virtuale ed entra nel registro delle operazioni del flusso che ha la posizione, come un funding del conto vero.
  Fuori ambito: replay storico; funding di posizioni non attribuite a un flusso oltre al saldo del conto.

  Contesto:
    Dato che "anna" ha registrato un conto "simulato" con saldo virtuale 1000 USDC
    E che il flusso "alfa" tiene sul conto un long BTC del valore di 500 USDC

  Scenario: Un long paga il funding con il tasso positivo
    Dato che il tasso reale di funding di BTC per l'ora è 0,01%
    Quando scocca l'ora
    Allora il saldo virtuale scende di 0,05 USDC
    E il registro delle operazioni di "alfa" ha un pagamento di funding di -0,05 USDC su BTC a quell'ora

  Scenario: Uno short incassa il funding con il tasso positivo
    Dato che il flusso "alfa" tiene invece uno short BTC del valore di 500 USDC
    E che il tasso reale di funding di BTC per l'ora è 0,01%
    Quando scocca l'ora
    Allora il saldo virtuale sale di 0,05 USDC
    E il registro delle operazioni di "alfa" ha un incasso di funding di 0,05 USDC su BTC a quell'ora

  Scenario: Una posizione chiusa prima dell'ora non paga quell'ora
    Dato che il flusso "alfa" chiude il long BTC prima che scocchi l'ora
    Quando scocca l'ora
    Allora il saldo virtuale non cambia per il funding
    E il registro di "alfa" non ha un funding su BTC a quell'ora

  Scenario: Le ore passate fra due letture del conto si regolano tutte una volta sola
    Dato che il conto non è stato letto per tre ore con il long BTC aperto
    Quando il conto si legge di nuovo
    Allora il registro di "alfa" ha tre pagamenti di funding su BTC, uno per ora, ciascuno col tasso della sua ora
    E una seconda lettura subito dopo non aggiunge pagamenti

  Scenario: Tasso reale non leggibile
    Dato che i dati pubblici del mercato vero non rispondono quando il conto si legge
    Quando il conto si legge di nuovo dopo che rispondono
    Allora le ore rimaste da regolare sono regolate col loro tasso, nessuna persa e nessuna due volte

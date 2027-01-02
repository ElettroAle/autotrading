# language: it
@R4.2.3
Funzionalità: R4.2.3 Esecuzione simulata degli ordini
  Come utente
  Voglio che la prova esegua gli ordini come li eseguirebbe l'exchange
  Perché costi, stop e funding pesino sul risultato come nel mercato vero

  Prezzo a mercato: apertura della candela successiva, con lo slippage a sfavore; commissioni e minimi di oggi.

  Contesto:
    Dato che "anna" ha il flusso "alfa" alla versione 3 con la strategia "Forza relativa" e l'intervallo di 60 minuti

  Scenario: Commissioni e slippage
    Dato che "anna" ha una strategia che apre long 0,01 "BTC" e la candela successiva apre a 60000
    Quando il worker esegue la prova di "anna"
    Allora la posizione è aperta a 60060
    E la commissione è tolta dal capitale virtuale

  Scenario: Ordine sotto il minimo
    Dato che il capitale virtuale non raggiunge l'ordine minimo
    Quando il worker esegue la prova di "anna"
    Allora l'ordine non è eseguito
    E il ciclo riporta il motivo

  Scenario: Stop loss tra due cicli
    Dato che "anna" ha una posizione di prova con stop a 59000
    E che la candela successiva scende a 58900
    Quando il worker esegue la prova di "anna"
    Allora la posizione è chiusa a 59000 meno lo slippage con motivo "stop loss"

  Scenario: Stop e take profit nella stessa candela
    Dato che "anna" ha una posizione di prova con stop a 59000 e take profit a 61000
    E che la candela successiva scende a 58900 e sale a 61100
    Quando il worker esegue la prova di "anna"
    Allora la posizione è chiusa a 59000 meno lo slippage con motivo "stop loss"

  Scenario: Funding
    Dato che "anna" ha una posizione di prova tenuta per tutto il periodo con un funding orario
    Quando il worker esegue la prova di "anna"
    Allora la posizione paga il funding di ogni ora del periodo

# language: it
@R4.2.2
Funzionalità: R4.2.2 Periodo e dati storici della prova
  Come utente
  Voglio provare la strategia su un periodo passato visto come allora
  Perché il risultato non usi informazioni che la strategia non avrebbe avuto

  A ogni istante simulato esistono solo le candele chiuse entro quell'istante.

  Contesto:
    Dato che "anna" ha il flusso "alfa" alla versione 3 con la strategia "Forza relativa" e l'intervallo di 60 minuti

  Scenario: Nessun dato successivo
    Dato che la candela di "ETH" aperta alle 10:00 sale del 50%
    Quando il worker esegue la prova di "anna" dalle 09:00 alle 12:00
    Allora il ciclo delle 10:00 mette "BTC" al primo posto
    E il ciclo delle 11:00 mette "ETH" al primo posto

  Scenario: Universo automatico
    Dato che "anna" ha il flusso "universo" con l'universo automatico di 2 asset
    E che i volumi di "SOL" superano gli altri dal 4 ottobre 2026
    Quando il worker esegue la prova di "universo" dal 3 al 7 ottobre 2026
    Allora "SOL" entra nella prova con il ciclo di lunedì 5 ottobre
    E la prova dichiara che mancano gli asset non più quotati

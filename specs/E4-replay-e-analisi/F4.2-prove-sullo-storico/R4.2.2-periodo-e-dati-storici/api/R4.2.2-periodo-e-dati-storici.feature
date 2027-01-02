# language: it
@R4.2.2
Funzionalità: R4.2.2 Periodo e dati storici della prova
  Come utente
  Voglio provare la strategia su un periodo passato visto come allora
  Perché il risultato non usi informazioni che la strategia non avrebbe avuto

  Periodo nel passato di al più 180 giorni, intervallo del flusso di almeno 60 minuti.

  Contesto:
    Dato che "anna" ha il flusso "alfa" alla versione 3 con la strategia "Forza relativa" e l'intervallo di 60 minuti

  Scenario: Periodo non valido
    Quando "anna" chiede la stima di una prova che finisce nel futuro
    Allora la richiesta è rifiutata con "il periodo del replay deve essere passato"

  Scenario: Periodo oltre 180 giorni
    Quando "anna" chiede la stima di una prova di 181 giorni
    Allora la richiesta è rifiutata con "il periodo della prova dura al più 180 giorni"

  Scenario: Intervallo del flusso sotto i 60 minuti
    Dato che "anna" ha il flusso "breve" con l'intervallo di 30 minuti
    Quando "anna" chiede la stima di una prova di "breve"
    Allora la richiesta è rifiutata con un motivo che nomina i 60 minuti

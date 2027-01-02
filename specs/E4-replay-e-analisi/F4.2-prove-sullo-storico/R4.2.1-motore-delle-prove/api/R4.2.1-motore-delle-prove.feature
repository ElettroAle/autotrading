# language: it
@R4.2.1
Funzionalità: R4.2.1 Motore delle prove sullo storico
  Come utente
  Voglio provare un flusso sullo storico, con capitale virtuale
  Perché veda che cosa avrebbe fatto la sua strategia prima di affidarle denaro vero

  La prova non usa il conto, non impegna capitale e non scrive nulla sul flusso.

  Contesto:
    Dato che "anna" ha il flusso "alfa" alla versione 3 con la strategia "Forza relativa" e l'intervallo di 60 minuti

  Scenario: Stima e conferma
    Quando "anna" chiede la stima di una prova dal 1 al 3 ottobre 2026
    Allora la stima è di 48 cicli senza costo di modello
    E nessuna prova è stata avviata
    Quando "anna" chiede la prova senza confermarla
    Allora la richiesta è rifiutata perché manca la conferma
    Quando "anna" chiede la prova confermandola
    Allora la prova è "in coda"

  Scenario: Prova di una bozza
    Dato che "anna" ha la bozza "alfa (copia)" del flusso
    Quando "anna" prova la bozza sugli asset "BTC" e "ETH"
    Allora la prova è "conclusa"
    E nessun ordine è arrivato all'exchange

  Scenario: Modifica solo per la prova
    Dato che "anna" ha il flusso "beta" con 5 forti su 6 asset
    Quando "anna" prova "beta" con 4 forti
    Allora la prova usa 4 forti
    E il flusso "beta" ha ancora 5 forti alla stessa versione

  Scenario: Cancellazione
    Dato che "anna" ha una prova conclusa
    Quando "anna" la cancella
    Allora la prova e i suoi cicli non esistono più

  Scenario: Isolamento
    Dato che "anna" ha una prova conclusa
    Quando "bruno" chiede le prove
    Allora non ne vede nessuna
    E "bruno" non può leggere, annullare né cancellare la prova di "anna"

  Scenario: Flusso discrezionale
    Dato che "anna" ha il flusso discrezionale "gamma"
    Quando "anna" chiede la stima di una prova di "gamma"
    Allora la richiesta è rifiutata perché la prova vale solo per le strategie classiche

# language: it
@R1.1.9
Funzionalità: R1.1.9 Orario fisso dei cicli
  Come utente
  Voglio che i cicli di un flusso partano a orari fissi, per esempio ogni giorno alle 00:00 UTC
  Perché le decisioni usino candele chiuse e siano confrontabili da un giorno all'altro

  Accanto all'intervallo del ciclo c'è il campo facoltativo "Orario di partenza", in ore e minuti UTC. Vuoto: i cicli
  partono dall'avvio come oggi. Impostato: i cicli partono all'orario e ai suoi multipli dell'intervallo (per esempio
  ogni 4 ore dalle 00:00: 00:00, 04:00, 08:00, ...).
  L'orario si accetta solo con un intervallo che divide 24 ore o è un multiplo di 24 ore; con un multiplo di 24 ore i
  giorni si contano dal 1 gennaio 1970.
  All'avvio e alla ripresa il primo ciclo è all'istante successivo dell'orario. Un ciclo eseguito subito su richiesta
  non sposta gli orari successivi. Un ciclo saltato perché il worker era fermo si recupera come oggi.
  Dashboard: il campo ha pulsante info ed errore sotto il campo; la Panoramica mostra il prossimo ciclo in ora locale
  con l'UTC fra parentesi. Strumenti MCP: creazione, modifica e lettura con l'orario, con gli stessi controlli. La
  modifica dell'orario è una versione nuova della configurazione (R1.1.3) e vale dal ciclo successivo.

  Scenario: Ciclo giornaliero a orario fisso
    Dato che "anna" ha il flusso "beta" con intervallo 1440 minuti e orario di partenza 00:00 UTC
    Quando "anna" avvia "beta" il 15/12 alle 14:30 UTC
    Allora il primo ciclo di "beta" è il 16/12 alle 00:00 UTC
    E il successivo il 17/12 alle 00:00 UTC

  Scenario: Intervallo di 4 ore
    Dato che "beta" ha intervallo 240 minuti e orario di partenza 00:00 UTC
    Quando "anna" avvia "beta" alle 09:10 UTC
    Allora il primo ciclo di "beta" è alle 12:00 UTC

  Scenario: Senza orario come oggi
    Dato che "beta" ha intervallo 60 minuti senza orario di partenza
    Quando "anna" avvia "beta" alle 09:10 UTC
    Allora i cicli di "beta" partono dall'avvio come oggi

  Scenario: Ciclo su richiesta
    Dato che "beta" ha intervallo 1440 minuti e orario di partenza 00:00 UTC
    Quando "anna" esegue subito un ciclo di "beta" alle 10:00 UTC
    Allora il ciclo successivo di "beta" resta alle 00:00 UTC del giorno dopo

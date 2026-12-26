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

  Scenario: Intervallo non compatibile
    Quando "anna" salva "beta" con intervallo 50 minuti e orario di partenza 00:00 UTC
    Allora il salvataggio è rifiutato con motivo "con un orario di partenza l'intervallo divide 24 ore o ne è un multiplo"

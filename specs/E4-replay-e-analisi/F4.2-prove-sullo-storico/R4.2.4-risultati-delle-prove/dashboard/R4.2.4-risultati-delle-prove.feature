# language: it
@R4.2.4
Funzionalità: R4.2.4 Risultati delle prove sullo storico
  Come utente
  Voglio avviare, seguire, leggere e confrontare le prove sullo storico, dalla dashboard (prima il telefono) e con gli strumenti MCP col mio accesso, e vederle in classifica accanto ai flussi veri
  Perché giudichi una strategia senza confonderne le prove con i risultati veri

  Contesto:
    Dato che "anna" ha la prova "alfa ottobre" conclusa e il flusso live "alfa"

  Scenario: Viste della prova
    Quando "anna" apre la prova
    Allora vede curva, posizioni chiuse, statistiche e cicli

  Scenario: Confronto con i flussi live
    Quando "anna" apre la classifica includendo le prove
    Allora la prova compare marcata accanto ad "alfa"
    E senza chiederle non compare

  Scenario: Distinto dai conti
    Quando "anna" apre il riepilogo dei conti
    Allora i risultati della prova non sono sommati a nessun conto

  Scenario: Cancellazione
    Quando "anna" cancella la prova
    Allora la prova e i suoi cicli non esistono più

  Scenario: Prova dalla pagina del flusso
    Dato che "anna" ha il flusso "beta" con 5 forti
    Quando "anna" sceglie "Prova sullo storico" dalla pagina di "beta"
    Allora si apre la nuova prova col flusso "beta" scelto

  Scenario: Prova di una modifica non salvata
    Dato che "anna" ha il flusso "beta" con 5 forti
    Quando "anna" porta i forti di "beta" da 5 a 4 senza salvare e avvia la prova
    Allora la prova usa 4 forti
    E "beta" non cambia

  Scenario: Stima prima dell'avvio
    Quando "anna" prepara una nuova prova di "alfa"
    Allora la nuova prova mostra quanti cicli farà
    E per una strategia classica nessun costo IA

  Schema dello scenario: Avanzamento
    Dato che "anna" ha una prova <stato>
    Quando "anna" apre le prove
    Allora la prova mostra l'avanzamento
    E si annulla

    Esempi:
      | stato    |
      | in coda  |
      | in corso |

  Scenario: Confronto tra prove
    Dato che "anna" ha anche la prova "alfa settembre" conclusa
    Quando "anna" sceglie le due prove concluse
    Allora ne vede le curve sovrapposte
    E le cifre affiancate

  Scenario: Solo tenere BTC
    Quando "anna" apre la prova
    Allora il risultato mostra il rendimento del solo tenere BTC nello stesso periodo

  Scenario: Le commissioni di una prova hanno due decimali
    Dato una prova conclusa con commissioni "143.66769753948285" USDC
    Quando l'utente apre la prova
    Allora le commissioni sono "143,67 USDC"

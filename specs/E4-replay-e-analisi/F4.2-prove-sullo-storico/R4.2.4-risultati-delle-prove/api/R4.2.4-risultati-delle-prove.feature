# language: it
@R4.2.4
Funzionalità: R4.2.4 Risultati delle prove sullo storico
  Come utente
  Voglio avviare, seguire, leggere e confrontare le prove sullo storico, dalla dashboard (prima il telefono) e con gli strumenti MCP col mio accesso, e vederle in classifica accanto ai flussi veri
  Perché giudichi una strategia senza confonderne le prove con i risultati veri

  Contesto:
    Dato che "anna" ha la prova "alfa ottobre" conclusa e il flusso live "alfa"

  Scenario: Confronto con i flussi live
    Quando "anna" apre la classifica includendo le prove
    Allora la prova compare marcata accanto ad "alfa"
    E senza chiederle non compare

  Scenario: Distinto dai conti
    Quando "anna" apre il riepilogo dei conti
    Allora i risultati della prova non sono sommati a nessun conto

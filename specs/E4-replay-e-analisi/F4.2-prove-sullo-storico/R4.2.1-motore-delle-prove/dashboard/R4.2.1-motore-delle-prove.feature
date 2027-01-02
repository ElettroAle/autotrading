# language: it
@R4.2.1
Funzionalità: R4.2.1 Motore delle prove sullo storico
  Come utente
  Voglio provare un flusso sullo storico, con capitale virtuale
  Perché veda che cosa avrebbe fatto la sua strategia prima di affidarle denaro vero

  La prova non usa il conto, non impegna capitale e non scrive nulla sul flusso.

  Contesto:
    Dato che "anna" ha il flusso "gamma" che decide con il modello "openrouter/deepseek-chat" ogni 60 minuti

  Scenario: Stima e conferma dalla pagina
    Quando "anna" prepara la prova di "gamma" dal 1 al 3 ottobre 2026
    Allora la pagina mostra 48 cicli, 48 chiamate al modello e il costo stimato
    Quando "anna" avvia la prova di "gamma"
    Allora la pagina chiede di confermare il costo
    E nessuna prova di "anna" è partita
    Quando "anna" conferma il costo della prova
    Allora la pagina segue la prova di "gamma"

  Scenario: Senza la chiave del fornitore dalla pagina
    Dato che "anna" ha poi tolto la chiave del fornitore del modello
    Quando "anna" prepara la prova di "gamma" dal 1 al 3 ottobre 2026
    Allora la pagina dice che la prova non è possibile perché manca la chiave del fornitore
    E la prova di "gamma" non si può avviare

  Scenario: Costo vero nel risultato
    Dato che "anna" ha una prova di "gamma" conclusa col modello
    Quando "anna" apre la prova di "gamma"
    Allora il risultato mostra il costo delle chiamate al modello
    E ogni ciclo della prova mostra il suo costo

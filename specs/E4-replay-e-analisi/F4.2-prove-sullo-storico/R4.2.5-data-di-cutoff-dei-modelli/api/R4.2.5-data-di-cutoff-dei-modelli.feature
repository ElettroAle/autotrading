# language: it
@R4.2.5
Funzionalità: R4.2.5 Data di cutoff dei modelli
  Come utente
  Voglio sapere se il modello poteva già conoscere il periodo di una prova
  Perché non mi fidi di un risultato viziato

  La data del catalogo vince; altrimenti vale quella indicata dall'utente per il modello.

  Contesto:
    Dato che "anna" ha il flusso "alfa" con intervallo 60 minuti e modello "openrouter/deepseek-chat", fonti indicatori, sentiment di alternative.me e notizie RSS

  Scenario: Cutoff dal catalogo
    Dato che il catalogo dichiara per il modello il cutoff 1 luglio 2026
    Quando "anna" chiede la stima di una prova da giugno 2026
    Allora la stima avvisa che il periodo precede il cutoff
    Quando il worker esegue la prova da giugno 2026
    Allora i risultati e la classifica la marcano "potenzialmente viziata"

  Scenario: Cutoff indicato dall'utente
    Dato che il catalogo non dichiara il cutoff del modello
    Quando "anna" indica per il modello il cutoff 1 marzo 2026
    E il worker esegue la prova da marzo 2026
    Allora la prova non è marcata

  Scenario: Cutoff sconosciuto
    Dato che il catalogo non dichiara il cutoff del modello
    Quando "anna" chiede la stima di una prova da giugno 2026
    Allora la stima avvisa "cutoff del modello sconosciuto, risultato da prendere con cautela"

  Scenario: Strategia classica
    Dato che "anna" ha anche il flusso classico "beta"
    Quando "anna" chiede la stima di una prova di "beta"
    Allora la stima non ha costo di modello né avvisi di cutoff

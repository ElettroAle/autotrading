# language: it
@R4.2.5
Funzionalità: R4.2.5 Data di cutoff dei modelli
  Come utente
  Voglio sapere se il modello poteva già conoscere il periodo di una prova
  Perché non mi fidi di un risultato viziato

  La data del catalogo vince; altrimenti vale quella indicata dall'utente per il modello.

  Contesto:
    Dato che "anna" ha il flusso "gamma" che decide con il modello "openrouter/deepseek-chat" ogni 60 minuti

  Scenario: Cutoff dal catalogo nella pagina
    Dato che il catalogo della pagina dichiara per il modello il cutoff 1 luglio 2026
    Quando "anna" prepara la prova di "gamma" dal 1 al 3 giugno 2026
    Allora la pagina avvisa "potenzialmente viziata: il periodo inizia prima del cutoff del modello, 1 luglio 2026"
    E non chiede la data di cutoff
    Quando "anna" ha una prova di "gamma" da giugno 2026 conclusa
    Allora le prove, il risultato e la classifica la marcano "potenzialmente viziata"

  Scenario: Cutoff indicato dalla pagina
    Quando "anna" prepara la prova di "gamma" dal 1 al 3 giugno 2026
    E "anna" indica nella pagina il cutoff 1 marzo 2026
    Allora la pagina non mostra avvisi di cutoff

  Scenario: Cutoff sconosciuto nella pagina
    Quando "anna" prepara la prova di "gamma" dal 1 al 3 giugno 2026
    Allora la pagina avvisa "cutoff del modello sconosciuto, risultato da prendere con cautela"

  Scenario: Strategia classica nella pagina
    Dato che "anna" ha il flusso "beta" con 5 forti
    Quando "anna" prepara la prova di "beta" dal 1 al 3 ottobre 2026
    Allora la pagina non mostra costi di modello né avvisi di cutoff

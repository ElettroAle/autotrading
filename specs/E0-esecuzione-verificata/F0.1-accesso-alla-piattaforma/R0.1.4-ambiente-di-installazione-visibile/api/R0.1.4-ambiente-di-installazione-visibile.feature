# language: it
@R0.1.4
Funzionalità: R0.1.4 Ambiente di installazione sempre riconoscibile
  Come utente
  Voglio sapere sempre se sto usando l'installazione "dev" o "prod"
  Perché non confonda l'installazione di sviluppo con quella di produzione

  Ogni installazione offre sia l'exchange reale sia quello di test: la rete di un conto la dice l'exchange scelto
  alla registrazione (R2.3.11) e la mostra l'avviso della rete (R2.3.10), non l'ambiente.

  Fuori ambito: rete dell'exchange di un conto.

  Schema dello scenario: Ogni risposta riporta il nome dell'ambiente
    Dato che l'installazione è configurata con l'ambiente "<ambiente>"
    Quando un utente riceve una qualunque risposta dalla piattaforma
    Allora la risposta riporta il nome dell'ambiente "<ambiente>"

    Esempi:
      | ambiente |
      | dev      |
      | prod     |

  Scenario: L'installazione non parte senza ambiente dichiarato
    Dato che la configurazione dell'installazione non dichiara l'ambiente
    Quando l'installazione viene avviata
    Allora l'avvio fallisce con il motivo "ambiente non dichiarato"

  Scenario: L'installazione non parte con un ambiente sconosciuto
    Dato che la configurazione dell'installazione dichiara l'ambiente "staging"
    Quando l'installazione viene avviata
    Allora l'avvio fallisce con il motivo "ambiente non ammesso: sono ammessi dev e prod"

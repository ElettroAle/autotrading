# language: it
@R1.7.2
Funzionalità: R1.7.2 Storico delle posizioni chiuse
  Come utente
  Voglio consultare le posizioni chiuse di un flusso con il loro risultato
  Perché valuti come opera il flusso operazione per operazione

  Ogni posizione chiusa di un flusso conserva: asset, direzione, leva, prezzo di apertura e di chiusura,
  istante di apertura e di chiusura, durata, PnL in valore e in percentuale del margine, commissioni di apertura
  e chiusura, motivo della chiusura, cicli di apertura e di chiusura.
  In E1 i motivi di chiusura sono: decisione dell'agente, comando manuale, stop del flusso, rimozione del conto,
  chiusa fuori dalla piattaforma (comprese le liquidazioni).
  Lo storico è ordinato dalla chiusura più recente.

  Fuori ambito: chiusura per stop loss, take profit e incasso, filtri per periodo e asset.

  Contesto:
    Dato che "anna" ha il flusso "alfa"

  Scenario: Posizione chiusa dall'agente
    Dato che il flusso "alfa" ha aperto alle 10:00 una posizione long su "BTC" con leva 2 e margine 50 USDC al prezzo 100000
    E che l'agente l'ha chiusa alle 12:30 al prezzo 102000 con commissioni totali 0,08 USDC
    Quando "anna" consulta lo storico delle posizioni chiuse del flusso "alfa"
    Allora lo storico contiene la posizione long su "BTC" con leva 2, apertura 100000 e chiusura 102000
    E la posizione ha durata 2 ore e 30 minuti
    E la posizione ha PnL 2 USDC pari al 4% del margine e commissioni 0,08 USDC
    E la posizione ha motivo di chiusura "decisione dell'agente"

  Scenario: Cicli e istanti di apertura e di chiusura
    Dato che il flusso "alfa" ha aperto una posizione su "BTC" nel ciclo delle 10:00 e l'agente l'ha chiusa nel ciclo delle 10:15
    Quando "anna" consulta lo storico delle posizioni chiuse del flusso "alfa"
    Allora la posizione ha ciclo di apertura delle 10:00 e ciclo di chiusura delle 10:15
    E la posizione ha per istanti di apertura e di chiusura quelli delle due esecuzioni

  Schema dello scenario: Motivi di chiusura
    Dato che una posizione del flusso "alfa" è stata chiusa per <evento>
    Quando "anna" consulta lo storico delle posizioni chiuse del flusso "alfa"
    Allora la posizione ha motivo di chiusura "<motivo>"

    Esempi:
      | evento                                | motivo                         |
      | stop del flusso                       | stop del flusso                |
      | rimozione del conto                   | rimozione del conto            |
      | chiusura manuale dell'utente          | comando manuale                |
      | liquidazione sull'exchange            | chiusa fuori dalla piattaforma |

  Scenario: Ordine dalla chiusura più recente
    Dato che il flusso "alfa" ha chiuso posizioni alle 09:00, alle 11:00 e alle 10:00
    Quando "anna" consulta lo storico delle posizioni chiuse del flusso "alfa"
    Allora lo storico elenca le posizioni chiuse alle 11:00, 10:00 e 09:00

  Regola: l'apertura di una posizione del flusso riassume tutte le parti eseguite nello stesso ciclo

    Scenario: apertura eseguita in parte a limite e per il resto a mercato
      Dato un flusso con esecuzione a limite che nel ciclo delle 12:00 apre short 10 SOL con leva 2
      E la parte a limite eseguita per 6 SOL a 58,00 con commissioni 0,05
      E scaduta l'attesa, il resto a mercato eseguito per 4 SOL a 58,50 con commissioni 0,10
      Quando la posizione si chiude per stop loss
      Allora la posizione chiusa riporta prezzo di apertura 58,20 e margine 291,00
      E le commissioni di apertura sono 0,15

    Scenario: apertura eseguita per intero a limite
      Dato un flusso con esecuzione a limite che apre long 2 ETH a 1.450,00 con leva 1
      Quando la posizione si chiude per take profit
      Allora la posizione chiusa riporta prezzo di apertura 1.450,00 e margine 2.900,00

    Scenario: aperture dello stesso asset in cicli diversi
      Dato un flusso che ha aperto e chiuso long BTC nel ciclo delle 08:00
      E che nel ciclo delle 12:00 apre di nuovo long 0,05 BTC a 47.000 con leva 1
      Quando la posizione si chiude per decisione dell'agente
      Allora la posizione chiusa riporta prezzo di apertura 47.000 e margine 2.350,00

# language: it
@R1.4.3
Funzionalità: R1.4.3 Contesto inviato all'agente
  Come utente
  Voglio che l'agente riceva a ogni ciclo un contesto completo del flusso
  Perché decida con le mie istruzioni, lo stato del flusso e i dati delle fonti attive

  Il contesto comprende:
  - le istruzioni dell'agente del flusso (ruolo, obiettivo, strategia) e le regole operative vigenti;
  - l'ora corrente e il tempo trascorso dall'avvio del flusso. L'avvio è il primo avvio del flusso: una pausa e una
    ripresa non lo spostano, così tempo e rendimento dall'avvio si riferiscono allo stesso inizio;
  - lo stato del flusso: capitale allocato, soldi del flusso (capitale allocato più PnL realizzato e funding, meno
    commissioni e profitti incassati: la base delle quote, R1.5.1), liquidità disponibile, valore complessivo,
    rendimento percentuale dall'avvio, posizioni aperte con asset, direzione, dimensione, leva, prezzo di ingresso,
    PnL non realizzato e prezzo di liquidazione;
  - i dati delle fonti attive per ogni asset e i pesi delle fonti;
  - i dati mancanti, dichiarati (R1.2.5).
  Le regole operative vigenti sono: al massimo una posizione per asset, azioni ammesse apri, chiudi, mantieni, aggiorna
  e inverti (R1.4.10), leva da 1 alla leva massima del flusso, formato obbligatorio della risposta.
  Istruzioni, regole operative e formato sono il system prompt predefinito, che l'utente può cambiare (R1.4.8).
  Il contesto non contiene il saldo del conto né credenziali, e degli altri flussi solo ciò che un'opzione del flusso
  aggiunge (esposizione degli altri flussi del conto, R5.5.5). Le opzioni del flusso aggiungono anche la memoria delle
  decisioni precedenti (R5.3.4, R5.3.5), le aperture bloccate dopo perdite consecutive (R5.5.2) e il costo di andata e
  ritorno di una posizione (R5.5.6). Un flusso di tipo classico non invia contesto al modello (R7.1.1).

  Fuori ambito: le aggiunte delle opzioni del flusso, che hanno i propri requisiti; la narrativa di un agente strategico.

  Contesto:
    Dato che "anna" ha il flusso "alfa" avviato alle 08:00 con asset "BTC, ETH", leva massima 5 e istruzioni "Sei un trader prudente"
    E che "anna" ha anche il flusso "beta" sullo stesso conto con asset "SOL"

  Scenario: Istruzioni e regole operative
    Quando il flusso "alfa" esegue un ciclo
    Allora il contesto contiene le istruzioni "Sei un trader prudente"
    E il contesto contiene le regole operative: al massimo una posizione per asset, azioni ammesse, leva da 1 a 5 e formato della risposta

  Scenario: Ora e tempo trascorso
    Quando il flusso "alfa" esegue un ciclo alle 10:30
    Allora il contesto contiene l'ora corrente 10:30 e il tempo trascorso dall'avvio di 2 ore e 30 minuti

  Scenario: Il tempo dall'avvio non riparte dopo una pausa
    Dato che il flusso "alfa" è stato messo in pausa e ripreso alle 10:00
    Quando il flusso "alfa" esegue un ciclo alle 10:30
    Allora il contesto contiene l'ora corrente 10:30 e il tempo trascorso dall'avvio di 2 ore e 30 minuti

  Scenario: Stato del flusso
    Dato che il flusso "alfa" ha capitale allocato 400 USDC, liquidità disponibile 250 USDC e una posizione long su "BTC" con leva 3
    E che il flusso "alfa" ha un rendimento dall'avvio del 2,5%
    Quando il flusso "alfa" esegue un ciclo
    Allora il contesto contiene capitale allocato 400 USDC e liquidità disponibile 250 USDC
    E il contesto contiene il rendimento dall'avvio del 2,5%
    E il contesto contiene il valore complessivo del flusso 410 USDC
    E il contesto contiene la posizione long su "BTC" con dimensione, leva 3, prezzo di ingresso, PnL non realizzato e prezzo di liquidazione

  Scenario: Soldi del flusso dopo le perdite
    Dato che il flusso "alfa" ha capitale allocato 400 USDC, liquidità disponibile 250 USDC e una posizione long su "BTC" con leva 3
    E che il flusso "alfa" ha perso 100 USDC in posizioni chiuse
    Quando il flusso "alfa" esegue un ciclo
    Allora il contesto contiene i soldi del flusso 300 USDC

  Scenario: Dati e pesi delle fonti attive per ogni asset
    Dato che il flusso "alfa" ha attiva la fonte "pivot" con peso 8
    Quando il flusso "alfa" esegue un ciclo
    Allora il contesto contiene i dati della fonte "pivot" per "BTC" e per "ETH" con peso 8

  Scenario: Solo il flusso, mai gli altri
    Dato che il flusso "beta" ha una posizione aperta su "SOL"
    Quando il flusso "alfa" esegue un ciclo
    Allora il contesto non contiene la posizione su "SOL"
    E il contesto non contiene il saldo del conto

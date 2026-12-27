# language: it
@R7.2.4
Funzionalità: R7.2.4 Universo automatico degli asset per volume
  Come utente
  Voglio che un flusso scelga da solo gli asset più scambiati e aggiorni la lista ogni settimana
  Perché la strategia lavori sempre sugli asset liquidi senza che li rivedo io

  Per ogni tipo di strategia, nella sezione Asset del flusso si sceglie fra "Lista" (come oggi) e "Universo automatico".
  Parametri dell'universo:
  - numero di asset N: da 1 a 100, predefinito 34;
  - giorni di volume G: da 7 a 90, predefinito 30;
  - età minima E in giorni di quotazione: da 0 a 365, predefinita 90.

  L'universo sono i primi N asset negoziabili sul conto del flusso per volume degli ultimi G giorni chiusi (somma per
  giorno di prezzo di chiusura per volume), fra quelli quotati da almeno E giorni. Pari volume: ordine alfabetico.
  Restano fuori gli asset non negoziabili sul conto e quelli assegnati a un altro flusso dello stesso conto (R1.1.2): si
  prende il successivo.

  L'universo si aggiorna nel primo ciclo dopo il lunedì alle 00:00 UTC, e al primo ciclo del flusso. Un asset uscito
  dall'universo con una posizione aperta si chiude nello stesso ciclo, con il motivo "uscito dall'universo". Se il
  calcolo fallisce resta la lista precedente e il ciclo lo registra.

  Dashboard:
  - nella creazione e nelle impostazioni, con "Universo automatico" compaiono i tre parametri, con pulsante info, e il
    pulsante "Mostra la lista di oggi", con posto, asset, volume ed età;
  - Panoramica: "34 asset, aggiornato lunedì 15/12 alle 00:00, prossimo 22/12", con gli asset entrati e usciti
    all'ultimo aggiornamento e la lista completa a richiesta;
  - Posizioni chiuse: il motivo "uscito dall'universo".

  Strumenti MCP: creazione e modifica con l'universo e i suoi parametri; la lettura del flusso e del suo stato riporta
  la lista corrente, l'ultimo e il prossimo aggiornamento, gli entrati e gli usciti; la lista di oggi si chiede anche
  prima di creare il flusso.

  Fuori ambito: criteri diversi dal volume, frequenze diverse da settimanale.

  Contesto:
    Dato che "anna" ha il conto simulato "sim"

  Scenario: Primi N per volume
    Dato che sul conto "sim" sono negoziabili 50 asset quotati da più di 90 giorni
    Quando "anna" crea il flusso "beta" con universo automatico di 34 asset su 30 giorni
    E "beta" esegue il primo ciclo
    Allora l'universo di "beta" sono i 34 asset col volume più alto degli ultimi 30 giorni chiusi

  Scenario: Età minima
    Dato che l'asset "NUOVO" è quotato da 40 giorni ed è il primo per volume
    Quando l'universo di "beta" con età minima 90 si aggiorna
    Allora "NUOVO" non è nell'universo

  Scenario: Asset non negoziabile sul conto
    Dato che l'asset "PAXG" è fra i primi per volume ma non è negoziabile sul conto "sim"
    Quando l'universo di "beta" si aggiorna
    Allora "PAXG" non è nell'universo e al suo posto c'è il successivo per volume

  Scenario: Asset di un altro flusso dello stesso conto
    Dato che il flusso "gamma" sul conto "sim" ha l'asset "SOL"
    Quando l'universo di "beta" si aggiorna
    Allora "SOL" non è nell'universo di "beta" e al suo posto c'è il successivo per volume

  Scenario: Aggiornamento settimanale
    Dato che "beta" ha il ciclo ogni 24 ore alle 00:00 UTC
    Quando "beta" esegue il ciclo di lunedì 22/12 alle 00:00
    Allora l'universo di "beta" si aggiorna
    E il ciclo di martedì 23/12 non aggiorna l'universo

  Scenario: Asset uscito con posizione aperta
    Dato che "beta" ha un long aperto su "ARB"
    E che "ARB" esce dall'universo all'aggiornamento
    Quando "beta" esegue il ciclo dell'aggiornamento
    Allora "beta" chiude il long su "ARB" con il motivo "uscito dall'universo"

  Scenario: Calcolo fallito
    Dato che i volumi non sono disponibili all'aggiornamento
    Quando "beta" esegue il ciclo dell'aggiornamento
    Allora l'universo di "beta" resta quello precedente
    E il ciclo registra "universo non aggiornato: volumi non disponibili"

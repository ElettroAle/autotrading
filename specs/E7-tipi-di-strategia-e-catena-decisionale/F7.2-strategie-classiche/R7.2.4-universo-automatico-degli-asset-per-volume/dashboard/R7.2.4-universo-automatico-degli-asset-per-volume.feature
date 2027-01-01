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
  Restano fuori gli asset non negoziabili sul conto: si prende il successivo. Quelli che hanno altri flussi dello
  stesso conto entrano come gli altri (R1.1.10).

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

  Scenario: Lista di oggi prima della creazione
    Quando "anna" sceglie "Universo automatico" con 34 asset e chiede "Mostra la lista di oggi"
    Allora la dashboard mostra 34 asset con posto, volume ed età

  Scenario: Universo nella Panoramica
    Dato che l'universo di "beta" si è aggiornato lunedì 15/12 con "SUI" entrato e "ARB" uscito
    Quando "anna" apre la Panoramica di "beta"
    Allora vede "34 asset, aggiornato lunedì 15/12 alle 00:00, prossimo 22/12"
    E "SUI" fra gli entrati e "ARB" fra gli usciti

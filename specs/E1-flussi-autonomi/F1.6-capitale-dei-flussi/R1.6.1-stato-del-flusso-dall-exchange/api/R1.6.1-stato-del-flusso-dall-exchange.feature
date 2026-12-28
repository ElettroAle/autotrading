# language: it
@R1.6.1
Funzionalità: R1.6.1 Stato del flusso attribuito dall'exchange
  Come utente
  Voglio che lo stato di ogni flusso sia ricavato da ciò che l'exchange mostra
  Perché capitale, posizioni e risultati di un flusso siano veri e non si mescolino con quelli degli altri flussi

  L'exchange conosce solo i totali del conto: la piattaforma non tiene una liquidità propria, ripartisce ciò che
  legge dall'exchange.
  - Le posizioni si leggono dall'exchange: una posizione appartiene al flusso del conto che ha quell'asset (R1.1.2).
  - Le esecuzioni (prezzo, quantità, commissione, PnL realizzato) e i pagamenti di funding si leggono
    dall'exchange a ogni ciclo, solo quelli nuovi, e la piattaforma li registra una sola volta nel proprio
    registro delle operazioni, che conserva l'intero storico anche quando l'exchange non lo mostra più. Un'esecuzione
    o un funding che l'exchange pubblica in ritardo, fino a un'ora dopo il suo istante, entra comunque nel registro.
  - Un'esecuzione è del flusso il cui ordine l'ha prodotta; le chiusure di stop, incasso ed emergenza sono ordini del
    flusso che chiudono (Bug 684); un ordine della piattaforma senza flusso (chiusura manuale dall'API o dagli strumenti
    MCP, R0.3.2) è del flusso che ha l'asset. Senza un ordine della piattaforma sono del flusso dell'asset solo
    la liquidazione e la chiusura esatta della posizione che il flusso si aspetta; ogni altra esecuzione non è di
    nessun flusso. Il funding è del flusso che ha la posizione sull'asset quando è pagato.
  - Per ogni flusso la piattaforma tiene i totali di PnL realizzato, commissioni, funding e posizione attesa per
    asset, aggiornati con le sole righe nuove: lo stato si legge dai totali, mai sommando lo storico, e i totali
    si possono sempre ricalcolare dallo storico.
  - Se l'exchange non conserva più tutte le esecuzioni avvenute dall'ultima lettura, il registro sarebbe
    incompleto: tutti i flussi del conto vanno in pausa con il motivo e arriva la notifica.
  - I soldi del flusso sono: capitale allocato, più PnL realizzato e funding delle sue esecuzioni, meno le sue
    commissioni e i profitti incassati (R3.4.1). La liquidità disponibile è: i soldi, meno il margine impegnato nelle
    sue posizioni aperte e nelle sue aperture a limite in attesa (R1.5.6).
  - Il valore complessivo del flusso è: i soldi più il PnL non realizzato delle sue posizioni. Il rendimento dall'avvio
    è il rendimento composto dei periodi tra le variazioni del capitale allocato (R1.1.7) e gli incassi (R3.4.3); senza
    variazioni è il valore complessivo rispetto al capitale allocato.
  Con un solo flusso sul conto e tutto il saldo allocato, i valori del flusso coincidono con quelli del conto.
  Il ciclo del flusso usa lo stesso stato: l'agente riceve questi valori, il controllo del rischio misura le quote
  sui soldi del flusso (R1.5.1) e blocca un'apertura il cui margine supera la liquidità disponibile (R1.5.3). Nel
  ciclo la liquidità disponibile non supera mai il margine libero del conto e non scende sotto zero.

  Il registro delle operazioni si consulta: per un flusso, le sue esecuzioni e i suoi pagamenti di funding; per un
  conto, le operazioni che non sono di nessun flusso. Le operazioni vanno dalla più recente, 50 per pagina; la
  pagina successiva parte dall'ultima operazione vista. Si filtrano per asset e per periodo (inizio compreso, fine
  esclusa).

  Fuori ambito: incasso dei profitti (R3.4.1) e prelievi dall'exchange.

  Contesto:
    Dato che "anna" ha il conto "test-1" con i flussi "alfa" (asset "BTC", capitale allocato 500 USDC) e "beta" (asset "ETH", capitale allocato 300 USDC)

  Scenario: Posizioni attribuite per asset
    Dato che sull'exchange il conto "test-1" ha posizioni aperte su "BTC" e su "ETH"
    Quando "anna" consulta lo stato del flusso "alfa"
    Allora il flusso "alfa" ha la sola posizione su "BTC"

  Scenario: Liquidità calcolata dalle esecuzioni
    Dato che le esecuzioni del flusso "alfa" hanno PnL realizzato 40 USDC e commissioni 2 USDC
    E che il flusso "alfa" ha 100 USDC impegnati come margine in posizioni aperte
    Quando "anna" consulta lo stato del flusso "alfa"
    Allora il flusso "alfa" ha liquidità disponibile 438 USDC

  Scenario: Valore complessivo e rendimento
    Dato che il flusso "alfa" ha liquidità disponibile 438 USDC e una posizione con margine 100 USDC e PnL non realizzato 12 USDC
    Quando "anna" consulta lo stato del flusso "alfa"
    Allora il flusso "alfa" ha valore complessivo 550 USDC
    E il flusso "alfa" ha rendimento dall'avvio del 10%

  Scenario: Le esecuzioni di un flusso non toccano l'altro
    Dato che le esecuzioni del flusso "alfa" hanno PnL realizzato 40 USDC
    Quando "anna" consulta lo stato del flusso "beta"
    Allora il flusso "beta" ha liquidità disponibile 300 USDC

  Scenario: Un solo flusso coincide con il conto
    Dato che "anna" ha il conto "test-2" con saldo 1000 USDC e il solo flusso "gamma" con capitale allocato 1000 USDC e nessuna operazione
    Quando "anna" consulta lo stato del flusso "gamma"
    Allora il flusso "gamma" ha liquidità disponibile 1000 USDC, uguale al margine disponibile del conto "test-2"

  Scenario: Lo storico del flusso resta intero quando l'exchange non lo mostra più
    Dato che le esecuzioni del flusso "alfa" hanno PnL realizzato 40 USDC e commissioni 2 USDC
    E che l'exchange non mostra più le esecuzioni del conto "test-1"
    Quando "anna" consulta lo stato del flusso "alfa"
    Allora il flusso "alfa" ha liquidità disponibile 538 USDC

  Scenario: Un'esecuzione letta di nuovo si conta una volta sola
    Dato che le esecuzioni del flusso "alfa" hanno PnL realizzato 40 USDC e commissioni 2 USDC
    E che il ciclo successivo legge di nuovo le stesse esecuzioni del conto "test-1"
    Quando "anna" consulta lo stato del flusso "alfa"
    Allora il flusso "alfa" ha liquidità disponibile 538 USDC

  Scenario: Un'esecuzione pubblicata in ritardo entra nel registro una volta sola
    Dato che le esecuzioni del flusso "alfa" hanno PnL realizzato 40 USDC e commissioni 2 USDC
    E che l'exchange pubblica in ritardo un'esecuzione del flusso "alfa" avvenuta 30 minuti prima con PnL realizzato -10 USDC
    E che il ciclo successivo legge di nuovo le stesse esecuzioni del conto "test-1"
    Quando "anna" consulta lo stato del flusso "alfa"
    Allora il flusso "alfa" ha liquidità disponibile 528 USDC

  Scenario: La liquidazione della posizione del flusso è del flusso
    Dato che il flusso "alfa" ha aperto 2 "BTC" con i propri ordini
    E che l'exchange liquida la posizione "BTC" con PnL realizzato -80 USDC
    Quando "anna" consulta lo stato del flusso "alfa"
    Allora il flusso "alfa" ha liquidità disponibile 420 USDC

  Scenario: Un ordine della piattaforma senza flusso è del flusso che ha l'asset
    Dato che un ordine della piattaforma senza flusso, come un comando manuale o uno stop, esegue su "BTC" una vendita con PnL realizzato -20 USDC
    Quando "anna" consulta lo stato del flusso "alfa"
    Allora il flusso "alfa" ha liquidità disponibile 480 USDC

  Schema dello scenario: Solo la chiusura esatta della posizione del flusso fuori dalla piattaforma è del flusso
    Dato che il flusso "alfa" ha aperto 2 "BTC" con i propri ordini
    E che sull'exchange una vendita di <quantità> "BTC" fuori dalla piattaforma realizza PnL <pnl> USDC
    Quando "anna" consulta lo stato del flusso "alfa"
    Allora il flusso "alfa" ha liquidità disponibile <liquidità> USDC

    Esempi:
      | quantità | pnl | liquidità |
      | 2        | -10 | 490       |
      | 1        | -5  | 500       |

  Scenario: Il funding della posizione del flusso è del flusso
    Dato che il flusso "alfa" ha aperto 1 "BTC" con i propri ordini
    E che sull'exchange la posizione "BTC" paga un funding di -3 USDC
    Quando "anna" consulta lo stato del flusso "alfa"
    Allora il flusso "alfa" ha liquidità disponibile 497 USDC

  Scenario: I totali del flusso si ricalcolano dallo storico
    Dato che il flusso "alfa" ha aperto 1 "BTC" con i propri ordini
    E che le esecuzioni del flusso "alfa" hanno PnL realizzato 40 USDC e commissioni 2 USDC
    E che sull'exchange la posizione "BTC" paga un funding di -3 USDC
    Quando si ricalcolano dallo storico i totali del flusso "alfa"
    Allora i totali ricalcolati del flusso "alfa" coincidono con quelli che legge il ciclo

  Scenario: Le operazioni del flusso si consultano a pagine dalla più recente
    Dato che il flusso "alfa" ha 60 esecuzioni registrate su "BTC", una al minuto
    Quando "anna" consulta le operazioni del flusso "alfa"
    Allora vede 50 operazioni, dalla più recente
    E la pagina successiva contiene le 10 operazioni più vecchie e nessun'altra pagina

  Scenario: Le operazioni del flusso si filtrano per periodo e comprendono il funding
    Dato che il flusso "alfa" ha esecuzioni registrate su "BTC" alle 10:00, alle 11:00 e alle 12:00
    E che il flusso "alfa" ha ricevuto un funding di 2 USDC su "BTC" alle 12:30
    Quando "anna" consulta le operazioni del flusso "alfa" dalle 11:00 alle 12:30
    Allora vede le esecuzioni delle 12:00 e delle 11:00, in quest'ordine
    E consultando dalle 11:00 alle 13:00 vede per primo il funding delle 12:30

  Scenario: Le operazioni del conto che non sono di nessun flusso si filtrano per asset
    Dato che il flusso "alfa" ha esecuzioni registrate su "BTC" alle 10:00, alle 11:00 e alle 12:00
    E che sul conto "test-1" ci sono acquisti fuori dalla piattaforma su "SOL" alle 12:10 e su "DOGE" alle 12:20
    Quando "anna" consulta le operazioni del conto "test-1" senza flusso sull'asset "SOL"
    Allora vede solo l'acquisto su "SOL" delle 12:10

  Regola: un flusso archiviato non ha posizioni aperte, qualunque flusso usi poi i suoi asset (Bug 815)

    Scenario: Un flusso archiviato non mostra le posizioni di un altro flusso
      Dato un flusso archiviato che operava su BTC
      E un altro flusso sullo stesso conto con una posizione aperta su BTC
      Quando l'utente legge lo stato del flusso archiviato
      Allora lo stato non riporta posizioni aperte
      E margine e risultato non realizzato sono zero
      E il valore del flusso viene dai soli totali del registro

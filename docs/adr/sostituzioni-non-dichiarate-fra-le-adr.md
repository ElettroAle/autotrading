# ADR sostituzioni-non-dichiarate-fra-le-adr — Sostituzioni non dichiarate fra le ADR

- Stato: proposta (28 dicembre 2026)
- Requisiti: nessuno (riallineamento della documentazione)
- Collegate: `CLAUDE.md` («Decisioni tecniche (ADR)»), ADR identita-delle-adr-indipendente-dal-ramo; ADR 0008 e 0013
  (forma della nota di sostituzione nello stato)

## Contesto

Il controllo completo del progetto del 28 dicembre 2026 ha trovato decisioni successive che hanno cambiato, in tutto o
in parte, decisioni precedenti senza dichiarare la sostituzione: l'ADR nuova non aveva la riga «Sostituisce», o la
dichiarava solo fra le «Collegate», e lo stato dell'ADR vecchia non diceva che una sua parte non vale più. Chi legge
l'ADR vecchia trova così una regola in vigore che il codice e le ADR successive hanno già cambiato. `CLAUDE.md` vuole
che un'ADR accettata non si riscriva, ma si sostituisca con una nuova che la dichiara superata.

## Decisione

Nessuna decisione nuova: si registrano soltanto le sostituzioni che le ADR più recenti avevano già deciso. Ogni voce
nomina l'ADR vecchia, la parte sostituita, l'ADR che l'ha decisa con la sua data e se la sostituzione è intera o in
parte.

- ADR 0004: il blocco di ogni vulnerabilità npm senza correzione → ADR eccezioni-delle-vulnerabilita-npm-con-scadenza
  (17 novembre 2026); l'esclusione degli scenari `@wip` → ADR nessun-test-escluso-o-saltato (21 novembre 2026); il
  blocco di ogni vulnerabilità dell'immagine senza correzione → ADR
  eccezioni-delle-vulnerabilita-dell-immagine-con-scadenza (25 novembre 2026); il blocco di ogni vulnerabilità Python
  senza correzione → ADR eccezioni-delle-vulnerabilita-python-con-scadenza (11 dicembre 2026); in parte.
- ADR 0013: il punto «rilascio senza credenziali OVH» → ADR 0144 (14 novembre 2026); in parte.
- ADR 0015: la generazione sulla macchina, per i segreti creati fuori dalla macchina → ADR 0071 (12 novembre 2026); la
  lettura di variabili e file dei segreti in `bootstrap.py` → ADR 0100 (13 novembre 2026); in parte.
- ADR 0016: la mappa unica degli errori → ADR 0027 (11 novembre 2026); la verifica del token nel solo adapter FastAPI →
  ADR 0091 (13 novembre 2026); in parte.
- ADR 0017: `Credentials` come indirizzo e chiave → ADR 0158 (14 novembre 2026); il conto che porta solo
  `SealedCredentials` → ADR campi-pubblici-del-conto-conservati-in-chiaro (15 novembre 2026); in parte.
- ADR 0018: la rete decisa da `APP_ENVIRONMENT` → ADR 0155 (14 novembre 2026); la verifica firmata su Hyperliquid che
  basta da sola → ADR firmatario-autorizzato-per-l-indirizzo-del-conto (15 novembre 2026); in parte.
- ADR 0019: la parte che non conserva il conto in chiaro → ADR campi-pubblici-del-conto-conservati-in-chiaro
  (15 novembre 2026); in parte.
- ADR 0022: la quantità di `size_for` mai oltre il valore → ADR 0066 (12 novembre 2026); la leva «in cross» → ADR 0095
  (13 novembre 2026); in parte.
- ADR 0023: la parte «ponte» in `bootstrap.py` → ADR 0089 (13 novembre 2026); la chiusura sempre per l'intera dimensione
  → ADR chiusura-parziale-in-percentuale (26 dicembre 2026); in parte.
- ADR 0024: la parte «ponte» in `bootstrap.py` → ADR 0089 (13 novembre 2026); l'importo fisso di 12 USDC → ADR 0079
  (13 novembre 2026); in parte.
- ADR 0025: `RemoveAccountUseCase` e `AccountRepositoryPort.remove` → ADR 0090 (13 novembre 2026); in parte.
- ADR 0026: il contesto `cycles` → ADR 0094 (13 novembre 2026); in parte.
- ADR 0027: il «`permanent` dichiarato da ogni errore» → ADR permanenza-decisa-dall-errore-base (16 novembre 2026); il
  passo del ciclo che fallisce «senza nuovi tentativi» → ADR errori-temporanei-ritentati-in-ogni-passo-del-ciclo
  (23 novembre 2026); in parte.
- ADR 0028: la composizione in `bootstrap.py` e le due fonti sentiment → ADR fonti-con-adapter-dichiarati
  (19 novembre 2026); in parte.
- ADR 0029: la parte «ponte» in `bootstrap.py` → ADR 0089 (13 novembre 2026); la verifica della chiave alla
  registrazione e alla sostituzione → ADR 0108 (13 novembre 2026); in parte.
- ADR 0031: la parte «ponte» in `bootstrap.py` → ADR 0089 (13 novembre 2026); la definizione del capitale libero → ADR
  capitale-libero-al-netto-del-valore-dei-flussi (16 novembre 2026); in parte.
- ADR 0033: la divisione del sentiment in due fonti → ADR fonti-con-adapter-dichiarati (19 novembre 2026); in parte.
- ADR 0035: la scrittura a mano del token → ADR 0071 (12 novembre 2026); in parte.
- ADR 0036: l'archiviazione solo da fermo e il conflitto sugli asset senza la bozza → ADR 0124 (14 novembre 2026); in
  parte.
- ADR 0040: la base della quota e dei limiti → ADR 0078 (13 novembre 2026); «porta al minimo» applicato a un'apertura
  con quota 0 → ADR apertura-con-quota-zero-senza-ordine (26 dicembre 2026); in parte.
- ADR 0041: la parte «ponte» in `bootstrap.py` → ADR 0089 (13 novembre 2026); l'orchestrazione dei passi e la raccolta
  delle fonti → ADR 0104 (13 novembre 2026); l'«Esecutore» → ADR 0112 (13 novembre 2026); i tipi del ciclo fuori
  dall'application e il caso d'uso del ciclo generico → ADR 0094 (13 novembre 2026); «nessun nuovo tentativo» → ADR
  errori-temporanei-ritentati-in-ogni-passo-del-ciclo (23 novembre 2026); la pianificazione da `anchor + k·interval`,
  con un orario di partenza → ADR orario-fisso-dei-cicli-sulla-griglia-dall-epoca (26 dicembre 2026); in parte.
- ADR 0042: il calcolo provvisorio di `CycleFlow` → ADR 0062 (12 novembre 2026); le porte opache → ADR 0082
  (13 novembre 2026); i ponti in `bootstrap.py` → ADR 0088 (13 novembre 2026); la parte «ponte» in `bootstrap.py` → ADR
  0089 (13 novembre 2026); il `FlowDirectory` che ritrova il tenant di ogni flusso → ADR 0096 (13 novembre 2026); la
  lettura dello stato del flusso con `ReadExchangeStateUseCase` → ADR 0097 (13 novembre 2026); gli ordini approvati
  attraverso `OrdersFromOrders` → ADR 0098 (13 novembre 2026); contesto dell'agente, decisione, rischio e registro del
  ciclo in `bootstrap.py` → ADR 0099 (13 novembre 2026); il lancio dei cicli con un thread per ciclo → ADR 0112
  (13 novembre 2026); in parte.
- ADR 0046: la parte «ponte» in `bootstrap.py` → ADR 0089 (13 novembre 2026); il contesto `cycles` → ADR 0094
  (13 novembre 2026); in parte.
- ADR 0047: il PnL calcolato come margine × leva × variazione → ADR 0070 (12 novembre 2026); la parte «ponte» in
  `bootstrap.py` → ADR 0089 (13 novembre 2026); in parte.
- ADR 0048: la parte «ponte» in `bootstrap.py` → ADR 0089 (13 novembre 2026); il nome `ReadSourceCommand` → ADR 0091
  (13 novembre 2026); il lettore per fonte scelto per nome → ADR fonti-con-adapter-dichiarati (19 novembre 2026); in
  parte.
- ADR 0050: la parte «ponte» in `bootstrap.py` → ADR 0089 (13 novembre 2026); in parte.
- ADR 0051: la parte «ponte» in `bootstrap.py` → ADR 0089 (13 novembre 2026); in parte.
- ADR 0052: la parte «ponte» in `bootstrap.py` → ADR 0089 (13 novembre 2026); il caso d'uso nel contesto `cycles` → ADR
  0094 (13 novembre 2026); in parte.
- ADR 0053: la regola di ammissione della riduzione → ADR 0068 (12 novembre 2026); il capitale disponibile
  all'ammissione di un aumento → ADR capitale-libero-al-netto-del-valore-dei-flussi (16 novembre 2026); in parte.
- ADR 0054: la parte «ponte» in `bootstrap.py` → ADR 0089 (13 novembre 2026); il ponte della rimozione del conto → ADR
  0090 (13 novembre 2026); in parte.
- ADR 0055: la parte «ponte» in `bootstrap.py` → ADR 0089 (13 novembre 2026); in parte.
- ADR 0056: la parte «ponte» in `bootstrap.py` → ADR 0089 (13 novembre 2026); in parte.
- ADR 0057: la provenienza degli intervalli di candela → ADR 0083 (13 novembre 2026); i periodi fissi delle medie e
  dell'RSI → ADR parametri-delle-fonti-come-liste-libere (22 novembre 2026); in parte.
- ADR 0061: la parte «ponte» in `bootstrap.py` → ADR 0089 (13 novembre 2026); il ponte `ManualClosingsRecordedInFlows` →
  ADR 0092 (13 novembre 2026); ogni chiusura manuale nello storico, ora solo quella che chiude tutta la posizione → ADR
  chiusura-parziale-in-percentuale (26 dicembre 2026); in parte.
- ADR 0063: la finestra di rilettura → ADR 0076 (12 novembre 2026); il punto «senza flusso (comando manuale, stop) il
  flusso che ha l'asset» → ADR chiusure-dei-flussi-con-il-flusso-nell-ordine (21 novembre 2026); la regola su quando si
  scrive il registro → ADR riconciliazione-periodica-dei-conti-con-posizioni-aperte (28 novembre 2026); in parte.
- ADR 0065: la parte «ponte» in `bootstrap.py` → ADR 0089 (13 novembre 2026); la regola «le chiusure non liberano
  liquidità prima dell'esecuzione» → ADR aperture-controllate-dopo-le-chiusure-del-ciclo (26 dicembre 2026); in parte.
- ADR 0067: la parte «ponte» in `bootstrap.py` → ADR 0089 (13 novembre 2026); il contesto e le conseguenze legate al
  margine cross → ADR 0095 (13 novembre 2026); in parte.
- ADR 0070: la parte «ponte» in `bootstrap.py` → ADR 0089 (13 novembre 2026); in parte.
- ADR 0075: la parte «ponte» in `bootstrap.py` → ADR 0089 (13 novembre 2026); in parte.
- ADR 0077: il punto «tutte quelle significative oltre la seconda» di `money_text` → ADR
  importi-ai-centesimi-nei-messaggi (16 dicembre 2026); in parte.
- ADR 0078: i soldi del flusso senza i profitti incassati → ADR capitale-libero-al-netto-del-valore-dei-flussi
  (16 novembre 2026); in parte.
- ADR 0079: la parte «ponte» in `bootstrap.py` → ADR 0089 (13 novembre 2026); in parte.
- ADR 0082: la parte «ponte» in `bootstrap.py` → ADR 0089 (13 novembre 2026); i tipi del ciclo fuori dall'application e
  il caso d'uso del ciclo generico → ADR 0094 (13 novembre 2026); in parte.
- ADR 0085: la parte «ponte» in `bootstrap.py` → ADR 0089 (13 novembre 2026); il contesto `cycles` → ADR 0094
  (13 novembre 2026); in parte.
- ADR 0086: la parte «ponte» in `bootstrap.py` → ADR 0089 (13 novembre 2026); la notifica delle chiusure e la traduzione
  degli eventi degli ordini in `bootstrap.py` → ADR 0092 (13 novembre 2026); in parte.
- ADR 0088: il contesto `cycles` → ADR 0094 (13 novembre 2026); in parte.
- ADR 0092: il contesto `cycles` → ADR 0094 (13 novembre 2026); in parte.
- ADR 0101: per intero, dall'ADR 0148 (14 novembre 2026).
- ADR 0103: le parti sul proxy → ADR 0148 (14 novembre 2026); in parte.
- ADR 0104: il grafo costruito a ogni ciclo con i soli nodi delle fonti attive → ADR 0105 (13 novembre 2026); in parte.
- ADR 0105: un compito `source` per fonte attiva, ora per coppia fonte-adapter → ADR fonti-con-adapter-dichiarati
  (19 novembre 2026); in parte.
- ADR 0107: lo scostamento 2 («La macchina resta `d2-2`») → ADR 0144 (14 novembre 2026); in parte.
- ADR 0109: le parti sul proxy → ADR 0148 (14 novembre 2026); in parte.
- ADR 0113: il punto sulle modifiche alle regole e alla revisione → ADR 0114 (13 novembre 2026); l'opzione scartata 4 →
  ADR revisione-che-fallisce-con-thread-aperti (15 novembre 2026); l'integrazione a mano delle pull request di
  Dependabot ammesse → ADR integrazione-automatica-degli-aggiornamenti-compatibili-di-dependabot (26 dicembre 2026); in
  parte.
- ADR 0117: Tailscale Serve e la dashboard raggiungibile dalla sola tailnet → ADR
  installazioni-raggiungibili-da-internet-con-tailscale-funnel (19 dicembre 2026); in parte.
- ADR 0118: la cache dei token in `sessionStorage` → ADR accesso-persistente-con-cache-msal-in-localstorage
  (16 novembre 2026); in parte.
- ADR 0124: il capitale libero → ADR capitale-libero-al-netto-del-valore-dei-flussi (16 novembre 2026); la copia senza
  conto e l'assegnazione con `PUT /flows/{flow_id}/assignment` → ADR bozza-configurata-dall-editor-e-duplica-con-conto
  (17 novembre 2026); in parte.
- ADR 0125: il form di assegnazione nella bozza → ADR assegnazione-della-bozza-nel-form-di-configurazione
  (17 novembre 2026); in parte.
- ADR 0126: la regola di rete `ExchangeNetwork.of_installation` → ADR 0155 (14 novembre 2026); in parte.
- ADR 0127: il rendimento sul capitale iniziale → ADR rendimento-composto-tra-le-variazioni-di-capitale
  (16 novembre 2026); in parte.
- ADR 0135: il rendimento del periodo come ultimo punto su primo punto → ADR
  rendimento-composto-tra-le-variazioni-di-capitale (16 novembre 2026); la fine del periodo sull'ultima equity
  registrata → ADR periodo-chiuso-sul-valore-attuale-del-flusso (23 dicembre 2026); in parte.
- ADR 0155: la rete scelta con `HYPERLIQUID_NETWORK` → ADR hyperliquid-testnet-come-adapter-dedicato (15 novembre 2026);
  in parte.
- ADR 0165: la somma dei limiti → ADR budget-di-memoria-alzato-per-il-server-mcp (24 novembre 2026); in parte.
- ADR apertura-del-flusso-come-somma-degli-ordini-dello-stesso-ciclo: il fattore «un flusso apre e chiude una posizione
  per intero» → ADR chiusura-parziale-in-percentuale (26 dicembre 2026); in parte.
- ADR canale-email-delle-notifiche-con-smtp: il servizio di posta dell'installazione → ADR server-di-posta-per-tenant
  (17 novembre 2026); l'invio dal servizio dell'installazione → ADR invio-dal-server-di-posta-del-tenant
  (17 novembre 2026); in parte.
- ADR canali-delle-notifiche-per-tipo-di-evento: la scelta come combinazione (Telegram, email, entrambi, nessuno) → ADR
  canali-delle-notifiche-come-insieme (17 novembre 2026); in parte.
- ADR conti-a-riquadri: per intero, dall'ADR elenco-dei-conti-e-pagina-del-conto (18 novembre 2026).
- ADR elenco-dei-conti-e-pagina-del-conto: la Zona di emergenza nella pagina Conti → ADR
  zona-di-emergenza-nella-pagina-del-conto (22 novembre 2026); in parte.
- ADR errori-temporanei-ritentati-in-ogni-passo-del-ciclo: le attese dei tentativi → ADR
  ritentativo-del-ciclo-entro-meta-dell-intervallo (23 novembre 2026); in parte.
- ADR eventi-notificabili-di-rischio-e-capitale: l'avviso `opening_blocked` per un'apertura con quota 0 → ADR
  apertura-con-quota-zero-senza-ordine (26 dicembre 2026); in parte.
- ADR indicatori-estesi-nel-domain: i flag `fibonacci`, `gann`, `ciclo` e `candele_estese` → ADR
  parametri-delle-fonti-come-liste-libere (22 novembre 2026); in parte.
- ADR intervallo-trascinando-sull-equity-curve: la granularità a giorni interi → ADR periodo-al-minuto
  (16 novembre 2026); in parte.
- ADR nessun-test-escluso-o-saltato: la parte «le fonti girano contro i servizi veri» → ADR
  fonti-provate-su-risposte-registrate (21 novembre 2026); i test con ordini sulla testnet in attesa del segreto → ADR
  test-testnet-con-ordini-cancellati (22 novembre 2026); in parte.
- ADR ordini-di-protezione-sull-exchange: il test di integrazione delle protezioni sulla testnet → ADR
  test-testnet-con-ordini-cancellati (22 novembre 2026); la cancellazione delle protezioni dopo ogni chiusura, ora solo
  dopo una chiusura totale → ADR chiusura-parziale-in-percentuale (26 dicembre 2026); in parte.
- ADR orizzonti-lunghi-del-forecast: gli orizzonti brevi fissi e l'orizzonte lungo a scelta → ADR
  parametri-delle-fonti-come-liste-libere (22 novembre 2026); in parte.
- ADR pagina-del-flusso-a-schede-sotto-un-periodo-comune: la granularità a giorni interi → ADR periodo-al-minuto
  (16 novembre 2026); in parte.
- ADR protezioni-ritentate-nel-ciclo: le attese dei tentativi → ADR ritentativo-del-ciclo-entro-meta-dell-intervallo
  (23 novembre 2026); in parte.
- ADR riepilogo-dei-risultati-nell-api: il guadagno nel periodo dalle sole equity registrate → ADR
  periodo-chiuso-sul-valore-attuale-del-flusso (23 dicembre 2026); in parte.
- ADR riepilogo-dei-risultati-nella-dashboard: il guadagno nel periodo mostrato anche con «Dall'inizio» → ADR
  riepilogo-senza-guadagno-nel-periodo-dall-inizio (23 dicembre 2026); in parte.
- ADR riparazione-delle-chiusure-doppie-fuori-dalla-piattaforma: la conseguenza «un flusso chiude una posizione per
  intero» → ADR chiusura-parziale-in-percentuale (26 dicembre 2026); in parte.
- ADR risposte-http-registrate-per-i-fornitori-a-chiave: il test `live` con la chiave vera fuori dalla suite → ADR
  fonti-provate-su-risposte-registrate (21 novembre 2026); in parte.
- ADR ritentativo-del-modello-nel-ciclo: il numero dei tentativi e le attese → ADR
  tentativi-del-modello-registrati-nel-ciclo (18 novembre 2026); in parte.
- ADR saldo-dalla-modalita-del-conto-hyperliquid: la regola del saldo in unified account e portfolio margin → ADR
  saldo-unified-comprensivo-del-risultato-aperto (20 novembre 2026); in parte.
- ADR server-mcp-in-un-container-proprio-con-accesso-entra: la libreria `mcp` → ADR
  server-di-autorizzazione-mcp-con-il-proxy-oauth-di-fastmcp (19 dicembre 2026); il container `mcp` tutto in sola
  lettura e senza segreti nuovi → ADR stato-del-proxy-oauth-cifrato-su-un-volume (19 dicembre 2026); in parte.
- ADR stato-del-flusso-in-ogni-notifica: lo stato dell'ultimo ciclo concluso nelle notifiche nate dentro un ciclo → ADR
  notifiche-del-ciclo-dopo-lo-stato-registrato (23 novembre 2026); in parte.
- ADR tendenza-lunga-sulle-candele-giornaliere: i flag e gli orizzonti fissi → ADR
  parametri-delle-fonti-come-liste-libere (22 novembre 2026); in parte.
- ADR viste-e-comandi-della-pagina-del-flusso: l'ordine e le viste → ADR
  pagina-del-flusso-a-schede-sotto-un-periodo-comune (16 novembre 2026); Modifica e Archivia tra i comandi del flusso →
  ADR impostazioni-del-flusso-dall-ingranaggio (17 novembre 2026); in parte.
- ADR zona-di-emergenza-in-fondo-alla-pagina: la zona nella home → ADR voce-generale-con-la-zona-pericolosa
  (17 novembre 2026); la zona nella pagina del flusso → ADR impostazioni-del-flusso-dall-ingranaggio (17 novembre 2026);
  la zona nella pagina dei conti → ADR zona-di-emergenza-nella-pagina-del-conto (22 novembre 2026); in parte.

Il corpo delle ADR vecchie non cambia: cambia solo la riga dello stato, con la stessa forma delle ADR 0008 e 0013
(«superata da ADR …» per la sostituzione intera, «; <parte> sostituita dall'ADR … (data)» per quella in parte). Le ADR
nuove ancora proposte dichiarano la sostituzione nella riga «Sostituisce»; quelle accettate non si toccano, e la
dichiarazione sta nello stato dell'ADR vecchia e in questo elenco.

## Conseguenze

- Lo stato di ogni ADR vecchia dell'elenco dice quali sue parti non valgono più e quale ADR le ha sostituite.
- Le ADR nuove proposte dell'elenco hanno la riga «Sostituisce»; le dichiarazioni che stavano solo fra le «Collegate»
  passano in quella riga.
- D'ora in poi ogni decisione che cambia una decisione precedente dichiara «Sostituisce» nell'ADR nuova, con la parte
  sostituita, e aggiunge la nota nello stato dell'ADR vecchia nello stesso lavoro.

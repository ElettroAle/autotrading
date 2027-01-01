---
paths:
  - "src/autotrading/*/flows/**"
  - "tests/**/flows/**"
  - "specs/E1-flussi-autonomi/F1.1-flussi-di-trading/**"
  - "specs/E1-flussi-autonomi/F1.5-rischio-ed-esecuzione/**"
  - "specs/E1-flussi-autonomi/F1.6-capitale-dei-flussi/**"
  - "specs/E1-flussi-autonomi/F1.2-ciclo-decisionale/**"
  - "specs/E1-flussi-autonomi/F1.7-registrazione-e-consultazione/R1.7.1-*"
  - "specs/E1-flussi-autonomi/F1.7-registrazione-e-consultazione/R1.7.2-*"
  - "specs/E1-flussi-autonomi/F1.7-registrazione-e-consultazione/R1.7.3-*"
---

# Contesto flows

Il flusso di trading: che cosa opera, con quali regole e con quale capitale.

## Glossario

- **Flow**: agente che opera in autonomia su un conto, con nome, asset, intervallo di ciclo, fonti, limiti di
  rischio e capitale allocato (R1.1.1). Il **tipo di strategia** dice come decide: `discrezionale` (predefinito, con
  modello IA, istruzioni e system prompt), `classica` (una strategia del catalogo del domain, senza modello, con le
  fonti che la strategia dichiara), `a_regole` (dichiarato, rifiutato al salvataggio finché R7.1.2 non c'è) (R7.1.1,
  ADR tipo-di-strategia-e-forza-relativa-deterministica).
- **Assets** del flusso: una lista scelta dall'utente o l'**universo automatico** (primi N asset per volume degli
  ultimi G giorni chiusi, quotati da almeno E giorni), scelto di nuovo dal ciclo e conservato per flusso (R7.2.4, ADR
  universo-automatico-degli-asset-per-volume).
- **Configuration version**: configurazione immutabile e numerata in ordine crescente; ogni modifica
  accettata ne crea una nuova (R1.1.3). Un ciclo usa la versione letta al suo inizio.
- **Flow status**: `draft` (bozza: la sola strategia, conto, capitale e asset facoltativi; nessun ciclo, nessun
  capitale impegnato, nessun conflitto di asset; ADR 0124, ADR bozza-configurata-dall-editor-e-duplica-con-conto),
  `stopped` (fermo), `active` (attivo), `paused` (in pausa, con il motivo se automatica), `archived` (archiviato,
  definitivo) (R1.1.4-R1.1.6).
- **Allocated capital**: quota del saldo del conto assegnata al flusso. **Free capital** del conto: saldo
  letto dall'exchange meno il valore complessivo dei flussi che tengono il conto, né in bozza né archiviati (R1.1.7,
  ADR capitale-libero-al-netto-del-valore-dei-flussi).
- **Funds** (soldi del flusso): capitale allocato, più PnL realizzato e funding, meno le commissioni e i profitti
  incassati; base delle quote e dei limiti percentuali del rischio (R1.5.1, ADR 0078, ADR
  capitale-libero-al-netto-del-valore-dei-flussi). **Available liquidity** del flusso: i soldi meno il margine delle
  sue posizioni aperte e quello delle sue aperture a limite in attesa (R1.6.1, R1.5.6). **Total value**: i soldi più
  il risultato non realizzato delle posizioni aperte. PnL, commissioni e funding vengono dai totali del registro.
- **Ledger** (registro delle operazioni): storico di ogni esecuzione e pagamento di funding di un conto, scritto una
  volta sola, con il flusso a cui appartiene o nessuno; **flow totals**: PnL realizzato, commissioni, funding e
  posizione attesa per asset di un flusso, aggiornati con le sole righe nuove (ADR 0063).
- **System prompt**: modello di testo della configurazione (`None` = predefinito della piattaforma, che il flusso segue
  finché l'utente non lo cambia), reso dal ciclo coi valori del flusso (R1.4.8). I segnaposti hanno un solo registro,
  `PromptPlaceholder` in `domain/flows/system_prompt.py`: predefinito, controllo, sostituzione, API e dashboard ne
  derivano, nessun nome di segnaposto ripetuto altrove (ADR system-prompt-del-flusso-come-modello-con-segnaposti).
- **Risk limits**: leva massima (obbligatoria) ed esposizione per operazione sul margine e sul valore
  (almeno una), in percentuale dei soldi del flusso; opzione "porta al minimo" (R1.5.1-R1.5.4).
- **Risk outcome** di una decisione: approvata, ridotta, bloccata (R1.5.x); scartata è di `agent` (R1.4.5).
- **Unattributable item**: posizione, esecuzione o variazione di saldo del conto che nessun flusso spiega
  (R1.6.2).
- **Closed position**: posizione di un flusso chiusa, con risultato e motivo di chiusura (R1.7.2).

## Regole

- **Asset condivisi** (R1.1.10, ADR quote-dei-flussi-su-un-asset-condiviso, che supera il divieto di R1.1.2): più
  flussi dello stesso conto possono avere lo stesso asset. Con un solo flusso la posizione dell'asset è quella
  dell'exchange; con due o più ogni flusso ha la sua quota, registrata dalla piattaforma, e la somma con segno delle
  quote è la posizione dell'exchange. Le posizioni di un flusso si leggono da un solo punto del domain, quota o
  exchange: nessun lettore le ricava da sé.
- **Nessuna liquidità propria**: lo stato del flusso si ricava da ciò che l'exchange mostra e dal registro delle
  operazioni. Le posizioni si attribuiscono per asset, e per quota se l'asset è condiviso. Un'esecuzione è del flusso del suo ordine; un ordine della
  piattaforma senza flusso è del flusso che ha l'asset; senza ordine della piattaforma solo liquidazione e chiusura
  esatta della posizione attesa sono del flusso dell'asset; il funding è del flusso che ha la posizione (ADR 0063).
  La piattaforma non tocca ciò che non attribuisce.
- Il registro si scrive solo con `RecordAccountExecutionsUseCase`, dalla riconciliazione del conto all'inizio e alla
  fine di ogni ciclo e dal controllo periodico dei conti con posizioni aperte (ADR
  riconciliazione-periodica-dei-conti-con-posizioni-aperte), leggendo dall'exchange solo ciò che è nuovo; il ciclo
  legge i totali, mai lo storico. Se
  l'exchange non conserva più tutto ciò che è avvenuto dall'ultima lettura, tutti i flussi del conto vanno in pausa
  con il motivo "registro delle esecuzioni incompleto" (ADR 0063).
- All'inizio del ciclo, dopo la riconciliazione, una posizione del conto su un asset del flusso diversa da quella
  attesa dal registro ferma il ciclo prima di ogni ordine e mette in pausa il flusso con il motivo "posizione X
  diversa da quella del flusso: attesa A, sul conto B" (ADR 0064). Prima della pausa il conto si riconcilia
  ancora una volta e il confronto si ripete: la pausa scatta solo se la differenza resta; se le esecuzioni non si
  rileggono il ciclo fallisce senza pausa (ADR 0075). Le esecuzioni degli ordini della procedura di verifica non
  appartengono a nessun flusso.
- Stati e transizioni sono regole del domain (`FlowAction`, `Flow`): avvia da fermo o da bozza (la bozza solo con
  conto, capitale e asset assegnati, ADR 0124), pausa da attivo, riprendi da in pausa, ferma da attivo o in pausa,
  archivia da fermo o da bozza; un flusso archiviato non si avvia e non si modifica (ADR 0036, ADR 0124).
- Un ciclo parte solo per un flusso attivo: `RunCycleUseCase` legge lo stato dentro il lock e, per un flusso non più
  attivo, finisce senza leggere, decidere, ordinare né registrare nulla (Bug 373, ADR
  guardia-dello-stato-del-flusso-nel-ciclo). Un ciclo già in corso si conclude.
- Il conto di un flusso fuori dalla bozza non cambia mai; una bozza riceve o cambia conto e capitale dall'editor
  (ADR bozza-configurata-dall-editor-e-duplica-con-conto). Un asset con posizione aperta non si toglie dalla
  configurazione (ADR riconciliazione-prima-di-togliere-un-asset-dal-flusso); un asset uscito dall'universo
  automatico con una posizione aperta si chiude nello stesso ciclo col motivo «uscito dall'universo» (R7.2.4).
- Lo stop chiude sempre le posizioni del flusso (decisione del proprietario), dopo il ciclo in corso; ogni
  posizione chiusa entra nello storico col motivo dello stop o della rimozione del conto (ADR 0055).
- La rimozione di un conto è un caso d'uso di `flows` (`RemoveAccountWithFlowsUseCase`, ADR 0090): senza conferma
  respinge un conto con flussi attivi o in pausa, poi uno con posizioni aperte (R1.1.8, R0.2.5); con conferma ferma
  i flussi del conto chiudendone le posizioni, rimuove il conto solo se nessuna posizione resta aperta, poi
  archivia i flussi. Le regole sono in `domain/flows/account_removal.py`; il conto si legge e si rimuove dalle porte
  `FlowAccountPositionsPort` e `FlowAccountRemovalPort`.
- Una posizione chiusa a mano (R0.3.2) entra nello storico del flusso che ha l'asset sul conto, col motivo
  "comando manuale", quando l'exchange conferma l'esecuzione (ADR 0061); una chiusura manuale parziale che lascia la
  posizione aperta non entra nello storico (ADR chiusura-parziale-in-percentuale).
- **Chiusura parziale** (R5.4.1, ADR chiusura-parziale-in-percentuale): `CloseIntent` porta una percentuale da 1 a
  100, nessuna vale 100. Le decisioni dell'agente la usano solo con l'opzione del flusso «Chiusura parziale»
  (`partial_close`, spenta per impostazione predefinita); il comando manuale la accetta sempre. `RiskCheck` misura
  una chiusura parziale su quantità e prezzo della posizione: parte chiusa sotto il minimo dell'exchange bloccata,
  residuo sotto il minimo chiusura totale con la correzione «residuo sotto il minimo dell'exchange: chiusa tutta».
  La posizione ridotta resta aperta, quindi nello stesso ciclo l'asset non prende un'apertura.
- Il capitale allocato cambia in ogni stato tranne archiviato: versione nuova della configurazione più una riga
  di cronologia; un aumento entro il capitale libero del conto letto ora, una riduzione che non porta sotto zero la
  liquidità del flusso letta dallo stato di R1.6.1 (ADR 0053, ADR 0068, ADR
  capitale-libero-al-netto-del-valore-dei-flussi).
- Il margine di una posizione è uno solo: quello che l'exchange dichiara (`marginUsed`, `AccountPosition.margin`),
  in ogni controllo e vista; solo lo storico delle posizioni chiuse tiene il margine dell'esecuzione di apertura,
  che l'exchange non dà più dopo la chiusura (ADR 0067).
- Ordine del controllo del rischio di un'apertura (`RiskCheck`): la quota 0 si blocca per prima, con «porta al minimo»
  acceso o spento, col motivo «quota 0: nessuna apertura» (Bug 777, ADR apertura-con-quota-zero-senza-ordine); poi il
  rinvio dopo le chiusure del ciclo, la sospensione delle aperture, il blocco del lato dopo perdite consecutive, la
  confidenza minima; poi leva, esposizione per operazione, esposizione complessiva, coerenza con lo stato (posizione o
  apertura in attesa sull'asset), liquidità, importo minimo; per ultimo il limite dell'esposizione del conto per
  direzione, che blocca senza ridurre (ADR controllo-dell-esposizione-del-conto-nel-rischio). Le decisioni di un ciclo
  si controllano nel loro ordine: ogni apertura approvata impegna il suo margine e le successive vedono la liquidità
  residua (ADR 0065); in un ciclo con chiusure le aperture si controllano dopo le chiusure, sulla
  liquidità riletta (ADR aperture-controllate-dopo-le-chiusure-del-ciclo).
- Gli ordini passano dal contesto `orders` (apertura, chiusura, esito reale); `flows` non parla con
  l'exchange per inviare ordini.

## Porte del contesto

- `FlowRepositoryPort`: flussi del tenant con la versione di configurazione in vigore; nome unico tra i non
  archiviati (ADR 0031); legge un flusso per id e ogni sua versione, salva lo stato e le versioni nuove
  senza toccare le precedenti (ADR 0036).
- `FlowAccountPort`: exchange e saldo del conto letti ora, dal contesto `accounts` attraverso il `worker`.
- `ModelSettingsPort`, `SourceSettingsPort`: modello e fonti con i parametri risolti, dai contesti `agent` e
  `sources`; un rifiuto arriva come `InvalidFlowSettingError` con il motivo del contesto che lo dà.
- `MarketsPort`: asset negoziabili ora sull'exchange, per nome dell'exchange.
- `AccountActivityPort`: ciò che l'exchange mostra del conto ora (posizioni con margine), letto dal `worker` e
  chiesto dall'API via HTTP interno (ADR 0063); nell'API la lettura passa dalla cache nella memoria del
  processo (ADR cache-delle-letture-del-conto-come-decorator-in-memoria).
- `AccountExecutionsPort`: esecuzioni, funding e movimenti del saldo (depositi, prelievi, trasferimenti) del conto da
  un istante, con l'indicazione se la finestra è completa, letti dal `worker` (ADR 0063, ADR
  movimenti-del-conto-nel-registro-con-cursore).
- `FlowLedgerPort`: cursore del conto, chiavi già registrate, scrittura delle righe nuove con i totali nella stessa
  transazione, totali dei flussi (ADR 0063), righe registrate dopo un istante per il saldo atteso della
  riconciliazione (ADR saldo-atteso-dalle-righe-del-registro-dopo-la-lettura-precedente).
- `FlowOperationsPort`: storico delle operazioni di un flusso o di un conto (solo fuori da ogni flusso, o tutte), con
  il nome del flusso su ogni riga: pagine di 50 per keyset dalla più recente con i totali del filtro in una sola query
  aggregata, ed esportazione dalla più vecchia letta in streaming; filtri per asset e periodo (ADR 0074, ADR 0080).
- `PlatformOrdersPort`: tra i `cloid` dati, quelli degli ordini registrati sul conto, con il flusso che li ha
  inviati (contesto `orders`).
- `ReconciliationRepositoryPort`: ultima lettura di ogni conto e non attribuibili registrati una volta (ADR 0045).
- `ClosedPositionsPort`: storico delle posizioni chiuse dei flussi (R1.7.2).
- `FlowPositionsPort`: chiusura di una posizione del flusso attraverso il `worker` (fill o rifiuto) (ADR 0055); la
  modifica non toglie un asset con posizione aperta, letta da `AccountActivityPort` (R1.1.3, ADR 0067).
- `FlowOpeningsPort`: ultima apertura eseguita del flusso su un asset, dagli ordini registrati (ADR 0055).
- `RunningCyclePort`: attesa della fine del ciclo in corso; advisory lock PostgreSQL con la chiave `lock_key`
  che l'esecutore dei cicli tiene per tutto il ciclo (ADR 0042, ADR 0055).
- `FlowTimingPort`: ancora dei cicli (ultimo avvio o ripresa) e motivo della pausa automatica di ogni flusso (ADR 0052).
- Nessun ponte verso gli altri contesti (ADR 0089): il contesto che usa un dato dichiara la sua porta nel
  proprio `ports.py`, l'adapter della tecnologia che ha il dato la realizza nella sua cartella, il caso d'uso
  orchestra, `bootstrap.py` solo collega. Così `agent` legge i flussi che usano una chiave.

## Ciclo decisionale

Il ciclo decisionale appartiene a `flows` (ADR 0094), che dichiara le porte verso gli altri contesti.
Contesto, decisione dell'agente e controllo del rischio sono casi d'uso di `flows` sulle sue porte del consumatore;
il registro del ciclo è `JsonCycleJournalAdapter` (ADR 0099).
Il ciclo è un grafo LangGraph in `application/flows/cycle_graph.py` (`CycleGraph`, ADR 0104, ADR 0105): ogni nodo
chiama la porta del suo passo, le fonti attive partono insieme con `Send`, il checkpointer del tenant
(`CycleCheckpointsPort`) salva lo stato dopo ogni nodo. `RunCycleUseCase` tiene le guardie (istante preso, lock,
pausa, notifica del fallimento). I valori nello stato devono essere serializzabili da LangGraph.

Il ciclo decisionale: quando parte, che passi esegue, come fallisce e che cosa ne resta.

### Glossario

- **Cycle**: un'esecuzione del ciclo decisionale di un flusso, con istante previsto ed effettivo, esito
  (`completed`, `failed`, `skipped`) e versione della configurazione in vigore (R1.2.1, R1.7.1).
- **Schedule** (`CycleSchedule`): primo ciclo all'avvio o alla ripresa del flusso, poi ogni intervallo da
  quell'istante; con l'orario di partenza facoltativo (ore e minuti UTC, solo con un intervallo che divide 24 ore o
  ne è un multiplo) i cicli cadono sulla griglia `1970-01-01T00:00Z + orario + k × intervallo`, il primo non prima
  dell'avvio o della ripresa (R1.1.9, ADR orario-fisso-dei-cicli-sulla-griglia-dall-epoca). Un ciclo su richiesta non
  sposta la pianificazione. Un ciclo è puntuale se parte entro 60 secondi dall'istante previsto, altrimenti il ritardo
  si registra.
- **Steps**, nell'ordine: lettura dello stato del flusso (per un flusso a universo automatico, prima il suo
  aggiornamento quando è dovuto: primo ciclo del flusso, poi primo ciclo dal lunedì 00:00 UTC; R7.2.4), raccolta
  delle fonti, composizione del contesto, decisione dell'agente, controllo del rischio, esecuzione degli ordini,
  aggiornamento dello stato, registrazione. Per un flusso classico la decisione è della strategia del domain:
  nessun modello, nessun costo, confidenza assente e confidenza minima non applicata; il registro conserva la
  «Decisione della strategia» (R7.2.5, ADR tipo-di-strategia-e-forza-relativa-deterministica).
- **Transient error**: può non ripetersi al ciclo successivo (rete, fornitore o exchange indisponibile,
  timeout). Si ritenta nello stesso ciclo; se nessun tentativo riesce fa fallire solo il ciclo (R1.2.3).
- **Permanent error**: si ripete finché l'utente non interviene (credito esaurito, chiave IA o credenziali
  revocate). Fa fallire il ciclo e mette in pausa i flussi coinvolti (R1.2.4).
- **Cycle record**: tutto ciò che il ciclo ha prodotto fino all'ultimo passo eseguito (R1.7.1).

### Regole

- **Fail fast**: un passo che non riesce solleva un errore tipizzato; il ciclo si interrompe al primo errore permanente
  o quando i tentativi di un errore temporaneo dello stesso passo sono finiti, senza ordini successivi. Un errore
  temporaneo della porta di un passo si ritenta nello stesso ciclo, fino a 5 volte dopo 5, 15, 30, 60 e 120 secondi e
  mai oltre metà dell'intervallo del flusso dall'istante previsto (ADR
  ritentativo-del-ciclo-entro-meta-dell-intervallo), con `TransientRetry` di `application/flows` e l'attesa di
  `CycleWaitPort`; le fonti restano assenti senza ritentativo (R1.2.5), il modello ha i propri tentativi, e degli ordini
  si ritenta il solo invio fallito, con lo stesso `cloid`, solo se l'exchange non lo conosce. Ogni tentativo fallito si
  registra nel ciclo (ADR errori-temporanei-ritentati-in-ogni-passo-del-ciclo). Un solo gestore centrale degli errori
  del ciclo registra il ciclo fallito e, per un errore permanente, mette in pausa i flussi e rilancia comunque (ADR
  della gestione degli errori).
- La natura transitoria o permanente la calcola l'errore base dal codice del sistema esterno conservato nella causa
  (ADR permanenza-decisa-dall-errore-base), non il punto che lo intercetta.
- **Nessuna sovrapposizione**: due cicli dello stesso flusso non sono mai in corso insieme, anche tra più
  processi; il ciclo previsto durante uno in corso è saltato e registrato (R1.2.2).
- **Flussi indipendenti**: un flusso lento o in errore non ritarda gli altri.
- Una fonte che non risponde non fa fallire il ciclo (R1.2.5): è assente e dichiarata.
- Il ciclo gira solo nel `worker`, l'unico che decifra le credenziali (ADR 0007).
- Le credenziali non compaiono mai nella registrazione del ciclo.

### Porte del ciclo

Repository dei cicli; orologio; esclusione per flusso; i passi del ciclo verso `sources`, `agent`, `orders`
e `notifications`, ciascuno con una porta di `flows` (ADR 0094). Il ciclo si compone per il tenant del suo
flusso (ADR 0096). Il conto del flusso si legge con `CycleAccessOpenerPort` e `CycleAccountReaderPort`, realizzate
dagli adapter di libsodium e Hyperliquid; la sequenza è in `ReadCycleAccountUseCase` (ADR 0097).
`FlowSummaryPort` dà i flussi in uso già riassunti per l'elenco con ultimo e prossimo ciclo (ADR 0052).
L'universo automatico si aggiorna con `RefreshFlowUniverseUseCase`, primo lavoro di `StartCycleFlowUseCase`, sulle
porte degli universi salvati per flusso, dei volumi giornalieri del conto e della chiusura degli asset usciti (ADR
universo-automatico-degli-asset-per-volume).

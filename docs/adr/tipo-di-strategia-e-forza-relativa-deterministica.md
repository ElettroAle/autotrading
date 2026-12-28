# ADR tipo-di-strategia-e-forza-relativa-deterministica — Tipo di strategia del flusso e strategia classica «Forza relativa» decisa nel dominio di flows

- Stato: proposta (27 dicembre 2026)
- Requisiti: US 828 R7.1.1, Task 862; US 830 R7.2.5, Task 863; R1.1.3, R1.4.x, R1.5.x, R3.1.2
- Collegate: ADR 0094 (ciclo in `flows`), ADR 0104 (grafo del ciclo con LangGraph), ADR 0116 (dashboard senza logica
  di business che l'API non esponga), ADR chiusura-parziale-in-percentuale, ADR orario-fisso-dei-cicli-sulla-griglia-dall-epoca;
  `.claude/rules/context-flows.md`, `.claude/rules/context-agent.md`, `.claude/rules/tech-dashboard.md`, `.claude/rules/tech-mcp.md`
- Verifica: prova

## Contesto e problema

Oggi ogni flusso decide con l'agente IA (F1.4). R7.1.1 introduce il tipo di strategia del flusso (Discrezionale,
Classica, A regole) e R7.2.5 la prima strategia classica, la forza relativa, che oggi gli studi fanno eseguire a un
modello gratuito con una regola fissa nelle istruzioni. Le due cose si sviluppano insieme: gli scenari di R7.1.1 usano
la «Forza relativa» come scheda del catalogo, e R7.2.5 esiste solo come tipo Classica.

## Fattori decisionali

- R7.1.1 e R7.2.5 (proprietario), per intero; vincolo del proprietario del 27 dicembre 2026: **nulla di ciò che c'è ora
  cambia comportamento**: i flussi esistenti restano discrezionali, con lo stesso prompt, gli stessi passi e gli stessi
  dati; nessuna migrazione che li tocchi.
- Vincolo del proprietario sulla dashboard: nessuna UI inventata; si riusano componenti, stili e forme già presenti.
- `CLAUDE.md`: un contesto nuovo nasce solo con decisione del proprietario → la strategia classica vive nel contesto
  `flows`, che possiede il ciclo decisionale (ADR 0094); `agent` resta l'agente IA. LangGraph solo in
  `application/flows/cycle_graph.py`. Regole di business nel domain, in un solo punto; errori tipizzati con motivo.
- ADR 0116: la dashboard non calcola regole: valori ammessi, frase riassuntiva e avviso di coerenza arrivano dall'API.
- Fuori perimetro: R7.1.2 e R7.1.3 (strategia a regole e suo editor), R7.2.6 (catalogo completo delle configurazioni
  predefinite), anteprima (R7.1.4), F7.4.

## Opzioni considerate

### 1. Decisione della strategia nel passo «decide» del grafo, che sceglie fra agente e strategia secondo il tipo

Il grafo resta quello di oggi (`load_state` → fonti → `compose_context` → `decide` → `risk_filter` → `execute` → ...).
Il passo `decide` chiede la decisione all'agente per un flusso discrezionale, esattamente come oggi, e alla strategia
del dominio per un flusso classico. Le decisioni della strategia sono gli stessi intenti (`OpenIntent`, `CloseIntent`,
`HoldIntent`, `ReverseIntent`) che il controllo del rischio, l'esecuzione e il registro già trattano.

- Pro: un solo percorso per rischio, esecuzione, aperture dopo le chiusure, storico e notifiche; il flusso discrezionale
  non cambia di una riga di comportamento.
- Contro: il passo `decide` ha due rami.

### 2. Un secondo grafo per le strategie classiche

- Contro: duplica rischio, esecuzione, registro e ritentativi; due cicli da mantenere allineati.

## Esito della decisione

Scelta: **opzione 1**.

### Conseguenze

- **Configurazione versionata.** La configurazione del flusso ha il tipo di strategia: `discrezionale` (predefinito),
  `classica`, `a_regole`. Una configurazione salvata senza il campo è discrezionale: nessuna migrazione, nessuna versione
  nuova per i flussi esistenti. Il tipo Classica porta la strategia del catalogo, i suoi parametri e la configurazione
  di partenza; i campi dell'agente (modello, memoria, istruzioni, system prompt, confidenza minima, contesti per
  l'agente) valgono solo per il discrezionale e un flusso classico non li richiede. Il tipo `a_regole` è dichiarato ma
  non ancora disponibile: un salvataggio con quel tipo è rifiutato con «strategia a regole non ancora disponibile» finché
  R7.1.2 non lo sviluppa.
- **Catalogo nel domain di `flows`.** Un catalogo delle strategie classiche, per ora con la sola «Forza relativa»: nome,
  frase su cosa fa, etichette, parametri a gruppi con valore predefinito, valori ammessi e testo info, configurazioni
  predefinite. In questo lavoro la forza relativa ha una configurazione predefinita, «14 giorni, 34 asset, 5 contro 5»,
  uguale ai valori predefiniti; il resto delle configurazioni arriva con R7.2.6. La configurazione di partenza resta
  nella versione; «modificata» quando i valori ne differiscono.
- **Forza relativa nel domain.** Una funzione pura che riceve i valori di classifica per asset, le posizioni aperte e i
  parametri, e restituisce per ogni asset l'intento, il posto, il valore, la categoria (forte, debole, neutro, fuori
  classifica) e il motivo nella forma «posto 3 su 34, variazione 336h +12,4%: forte, già long, mantiene». Regole di
  R7.2.5 per intero: pari valore in ordine alfabetico, deboli scelti fra i non forti, fascia di uscita, asset senza valore
  fuori classifica con la posizione mantenuta, dato minimo («dato disponibile per 2 asset su 6, sotto il minimo del 50%:
  mantiene»), forti più deboli non oltre gli asset del flusso. Apertura con la quota come frazione del margine, la leva,
  lo stop loss e il take profit della strategia in percentuale dal prezzo di ingresso, con lo stesso meccanismo dello stop
  e del take profit predefiniti del flusso (R3.1.2). Gli ordini seguono l'esecuzione del flusso.
- **Fonti attivate dalla strategia.** Un flusso classico ha le fonti che la strategia dichiara (per la forza relativa la
  fonte `indicatori` con la variazione al periodo scelto), derivate dai parametri al salvataggio e in sola lettura.
- **Ciclo.** Il passo `decide` di un flusso classico non chiama il modello: nessun costo, nessuna chiamata, nessun
  contesto composto per il modello. Le decisioni passano dal controllo del rischio come oggi, quindi i limiti del flusso
  si applicano anche alla strategia. La confidenza di una decisione della strategia è assente («—») e la confidenza minima
  non si applica. Il registro del ciclo, al posto della risposta del modello, conserva la «Decisione della strategia»:
  per ogni asset valori letti, posto, categoria, azione e motivo.
- **API.** Catalogo delle strategie (definizioni dei parametri e configurazioni predefinite) e un'anteprima della
  configurazione che, dati tipo, strategia, parametri e limiti di rischio, restituisce la frase riassuntiva, gli errori
  dei parametri e l'avviso di coerenza col rischio («10 posizioni da 6% di margine fanno 60%, il massimo complessivo è
  50%: le ultime aperture verrebbero ridotte»), calcolati nel domain. Creazione, modifica, lettura, duplicazione,
  esportazione e importazione portano tipo, strategia, parametri e configurazione di partenza. Il confronto delle versioni
  mostra tipo, strategia e differenze dei parametri («forti 5 → 4»). Elenco e classifica dei flussi portano il tipo e la
  strategia, con filtro per tipo.
- **Strumenti MCP.** Creazione e modifica accettano tipo, strategia e parametri, con gli stessi errori; lettura del flusso,
  elenco e classifica riportano tipo, strategia e configurazione di partenza; lettura del ciclo riporta la classifica con
  posto, valore, categoria, azione e motivo.
- **Dashboard**, solo con componenti esistenti: in creazione la sezione «Come decide» con i gruppi «Con l'IA»,
  «Strategie classiche» e «Regole tue» (la scheda «A regole» non selezionabile finché R7.1.2 non c'è) e nessuna scheda
  preselezionata; il resto del form dopo la scelta; per Classica la lista delle configurazioni predefinite, il pannello dei
  parametri a gruppi con pulsante info, predefinito, valori ammessi ed errore sotto il campo, la frase riassuntiva in cima
  aggiornata dall'anteprima dell'API, l'avviso di coerenza; fonti della strategia in sola lettura con «attivata dalla
  strategia». Modifica con lo stesso form; cambio di tipo o strategia con la conferma che elenca le posizioni aperte.
  Pagina del flusso: etichetta del tipo e della strategia nell'intestazione, scheda «Strategia» e tabella della classifica
  dell'ultimo ciclo nella Panoramica (colonna asset fissa su telefono), «Decisione della strategia» nei Cicli senza costo
  del modello, confidenza «—» nelle Decisioni; etichetta e filtro del tipo nell'elenco e nella classifica.
- **Specifiche.** `.feature` di R7.1.1 e R7.2.5 sotto `specs/E7-tipi-di-strategia-e-catena-decisionale/`, una cartella
  per sistema come da `.claude/rules/specs.md`.

## Ulteriori informazioni

- US 828 R7.1.1, US 830 R7.2.5; Feature F7.1 (647) e F7.2 (659), Epic E7 (646).

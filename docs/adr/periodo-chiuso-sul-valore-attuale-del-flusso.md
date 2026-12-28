# ADR periodo-chiuso-sul-valore-attuale-del-flusso — Il periodo che arriva a ora si chiude sul valore attuale del flusso

- Stato: proposta (23 dicembre 2026)
- Requisiti: Bug 849, Task 850; R6.4.2, R2.2.6, R2.4.2, R3.4.3
- Sostituisce: nell'ADR nomi-e-istanti-dei-guadagni, «Il calcolo resta: il proprietario lo ha confermato ritirando il
  Bug 603» (guadagno nel periodo fino all'ultimo ciclo); nell'ADR riepilogo-dei-risultati-nell-api, il guadagno nel
  periodo dalle sole equity registrate; nell'ADR 0135, la fine del periodo sull'ultima equity registrata
- Collegate: ADR rendimento-del-periodo-nelle-statistiche, ADR 0120 (equity per ciclo), ADR 0135 (classifica), ADR
  riepilogo-dei-risultati-nell-api, ADR cache-delle-letture-del-conto-come-decorator-in-memoria
- Verifica: prova

## Contesto e problema

Guadagno nel periodo (`FlowResults`), rendimento delle statistiche (`FlowStatistics`) e rendimento e drawdown della
classifica (`FlowRanking`) vanno dalla prima all'ultima equity registrata dai cicli nel periodo (`FlowReturn.over`). Il
guadagno attuale è invece letto adesso. Con un ciclo al giorno il periodo si ferma fino a un giorno prima: il 22 dicembre
Studio 16 mostrava +1,06% nel periodo «Dall'inizio» contro −4,07% di guadagno attuale, e con il periodo «24 ore» un
guadagno di 0, perché nella finestra c'era una sola equity. A novembre il proprietario aveva tenuto il calcolo (ritiro
del Bug 603) perché un valore aggiornato sembrava chiedere un job che registrasse l'equity di continuo.

## Fattori decisionali

- Decisione del proprietario (23 dicembre 2026, in chat): il periodo che arriva a ora si chiude sul valore attuale; nessun
  job continuo, nessuna lettura in più quando nessuno guarda.
- ADR rendimento-del-periodo-nelle-statistiche: «valore alla fine» del periodo; con «Dall'inizio» statistiche e riepilogo
  coincidono. Lo scenario di R2.2.6 «Rendimento del periodo con un incasso» misura già fino al valore di ora.
- Il valore attuale è già letto dalla richiesta del riepilogo (`ReadFlowStateUseCase`, attraverso la cache delle letture
  del conto): usarlo non aggiunge chiamate all'exchange al riepilogo.
- `FlowReturn` resta l'unico calcolo del rendimento (R3.4.3).

## Opzioni considerate

1. Aggiungere in coda alla curva del periodo un punto non registrato, il valore attuale, quando il periodo arriva a ora.
2. Un job che registri l'equity di ogni flusso a intervalli brevi.
3. Lasciare il calcolo e dire in pagina a quale istante si riferisce il guadagno nel periodo.

## Esito della decisione

Scelta l'opzione 1.

- Una finestra arriva a ora quando non ha fine o la sua fine è dopo l'istante di ora (`TimeWindow`, nel domain).
- La curva del periodo è un concetto del domain: le equity registrate dai cicli nella finestra, più, se la finestra arriva
  a ora, l'equity del flusso letta ora (`EquitySnapshot.of_state(now, state)`), mai registrata. Un intervallo che finisce
  prima di ora resta sulle sole equity registrate.
- Il punto iniziale non cambia: la prima equity registrata nella finestra (lo scenario di R2.2.6 lo richiede).
- La curva del periodo serve guadagno nel periodo (`ReadFlowResultsUseCase`, quindi anche l'elenco dei flussi), rendimento
  delle statistiche (`ReadFlowStatisticsUseCase`) e rendimento e drawdown della classifica (`RankFlowsUseCase`); i tre la
  costruiscono con la stessa regola del domain, senza ripeterla. Le variazioni di capitale si incatenano come oggi,
  fino all'istante di ora.
- Statistiche e classifica leggono lo stato del flusso con `ReadFlowStateUseCase` solo quando la finestra arriva a ora.
  Nella classifica compare ancora solo un flusso con almeno un ciclo registrato nel periodo (R2.4.2): il valore di ora
  non basta per entrarci.
- La curva dell'equity disegnata nei grafici (R2.2.3) resta sui soli cicli.

### Conseguenze

- Con «Dall'inizio» guadagno nel periodo e guadagno attuale coincidono; con «24 ore» e un ciclo al giorno il periodo va
  dal ciclo nella finestra a ora, non più 0.
- Statistiche e classifica, che leggevano solo il database, leggono lo stato attuale di ogni flusso a ogni richiesta con
  la finestra aperta, come già fa l'elenco dei flussi; la cache delle letture del conto ne contiene il costo.
- Nessun lavoro in background.

## Alternative scartate

- Job di registrazione continua (opzione 2): carico costante e dati da conservare per un'informazione che serve solo a
  chi guarda; scartato dal proprietario.
- Dire l'istante in pagina (opzione 3): era la strada del Bug 612; non toglie la differenza tra i due numeri.

## Prove

- Unit test della curva del periodo (finestra aperta, finestra chiusa prima di ora, nessuna equity registrata) e dei tre
  casi d'uso con la lettura dello stato solo a finestra aperta.
- Scenari: in R6.4.2 il periodo che arriva a ora e un solo ciclo nelle ultime 24 ore; in R2.2.6 un intervallo chiuso nel
  passato resta sui cicli; in R2.4.2 il rendimento fino al valore di ora.

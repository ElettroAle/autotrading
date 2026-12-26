# ADR aperture-controllate-dopo-le-chiusure-del-ciclo — Le aperture di un ciclo con chiusure si controllano dopo le chiusure, sullo stato riletto

- Stato: proposta (26 dicembre 2026)
- Requisiti: Bug 782, Task 783; R1.5.3, R1.5.5, R1.4.10
- Sostituisce: ADR 0065 nella sola regola «le chiusure non liberano liquidità prima dell'esecuzione: la liberano al ciclo
  successivo»; il resto dell'ADR 0065 resta in vigore
- Collegate: ADR 0065 (liquidità impegnata dalle aperture dello stesso ciclo), ADR inversione-in-due-passi-nel-ciclo,
  ADR 0094 (ciclo in `flows`), ADR 0104 e 0105 (grafo LangGraph del ciclo), ADR
  errori-temporanei-ritentati-in-ogni-passo-del-ciclo; `.claude/rules/context-flows.md`
- Verifica: prova

## Contesto e problema

Per l'ADR 0065 tutte le decisioni di un ciclo si controllano sulla liquidità letta all'inizio e una chiusura libera
liquidità solo al ciclo successivo. Su un flusso con la liquidità quasi tutta impegnata una rotazione (chiudi un asset,
apri un altro) blocca l'apertura con «liquidità del flusso insufficiente», che resta non fatta per un intervallo intero:
24 ore su un flusso giornaliero (Studio 1-4, 28-30 novembre 2026). Il ciclo ha già un secondo passo dopo l'esecuzione,
per le inversioni (R1.4.10): riconcilia il conto, rilegge lo stato e controlla le aperture delle inversioni.

## Fattori decisionali

- Decisione del proprietario, 3 dicembre 2026 (Bug 782): in ogni flusso, senza opzioni, il ciclo esegue prima le
  chiusure, poi rilegge lo stato e controlla le aperture con la liquidità reale dopo le chiusure. Una chiusura rifiutata
  o fallita non libera nulla. Restano l'ordine del controllo (leva, esposizione, coerenza, importo minimo), l'ordine tra
  le aperture e l'impegno del margine di ogni apertura approvata per le successive. Fuori ambito: inversioni, modifiche
  di stop e obiettivo, limiti diversi dalla liquidità.
- ADR inversione-in-due-passi-nel-ciclo: secondo passo `reverse` con `ReverseCyclePositionsUseCase` (riconciliazione,
  stato riletto, `RiskCheck`, guardia delle perdite, avvisi di aperture ridotte o bloccate, invio).
- `CLAUDE.md`: nessuna duplicazione, una responsabilità per caso d'uso, regole di business nel domain.

## Opzioni considerate

### 1. Il secondo passo del ciclo controlla anche le aperture rinviate dalle chiusure

- Pro: riusa il passo che già riconcilia, rilegge, controlla e invia: una sola sequenza per le aperture dopo le
  chiusure, inversioni e rotazioni.
- Pro: la liquidità è quella vera dopo le chiusure (prezzo, PnL, commissioni), non una stima.
- Contro: un ciclo con chiusure e aperture fa due esecuzioni verso l'exchange e una riconciliazione in più.

### 2. Il primo controllo stima la liquidità liberata dalle chiusure

- Contro: la liquidità di una chiusura si conosce solo dopo l'esecuzione; una chiusura rifiutata lascerebbe aperture
  senza copertura (motivo dell'ADR 0065).

## Esito della decisione

Scelta: **opzione 1**.

### Conseguenze

- **Primo controllo** (`risk_filter`): se il ciclo ha almeno una chiusura approvata (chiusura o inversione), ogni
  apertura del ciclo non si controlla ancora: diventa un'apertura rinviata alle chiusure, come l'apertura di
  un'inversione. Senza chiusure approvate il ciclo resta com'è oggi, un solo controllo e una sola esecuzione. La
  regola che decide il rinvio sta nel domain, in un solo punto. `RiskReview.reversing` diventa il segnale generale
  «aperture dopo le chiusure» e il nodo del grafo e il caso d'uso del secondo passo prendono un nome che lo dice
  (per esempio nodo `open_after_closes`, `OpenAfterClosesUseCase`), restando il passo delle inversioni.
- **Secondo passo**: riconcilia il conto e rilegge lo stato come oggi, poi controlla con un solo `RiskCheck`, nell'ordine
  delle decisioni dell'agente, le aperture delle inversioni e quelle rinviate: ogni apertura approvata impegna il suo
  margine per le successive (ADR 0065). L'apertura di un'inversione la cui chiusura non è eseguita resta bloccata con
  «chiusura non eseguita» (R1.4.10); un'apertura rinviata non dipende da una chiusura precisa e si controlla sulla
  liquidità reale, quindi dopo una chiusura rifiutata resta bloccata come oggi. Guardia delle perdite, avvisi e invio
  come per le inversioni.
- **Registro del ciclo**: l'esito di un'apertura rinviata è quello del secondo controllo; il registro mostra le chiusure
  eseguite prima delle aperture controllate dopo, e per ogni apertura controllata dopo le chiusure la liquidità con cui
  è stata controllata.
- `.claude/rules/context-flows.md`: la regola «una chiusura non libera liquidità prima dell'esecuzione (ADR 0065)»
  diventa «in un ciclo con chiusure le aperture si controllano dopo le chiusure, sulla liquidità riletta (ADR
  aperture-controllate-dopo-le-chiusure-del-ciclo)».
- **Specifiche**: gli scenari del Bug 782 entrano in R1.5.3 (worker) in una `Regola` che cita il Bug.

## Ulteriori informazioni

- Bug 782, passi di riproduzione e decisione del proprietario del 3 dicembre 2026.

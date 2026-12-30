# ADR flussi-classici-senza-le-serie-dei-timeframe — Le fonti di un flusso classico non leggono le candele dei due timeframe

- Stato: proposta (29 dicembre 2026)
- Task: 891 (Bug 890); requisiti R7.1.1, R7.2.5, R7.2.7

## Contesto e problema

La strategia classica attiva le sue fonti lasciando ai parametri non letti il valore predefinito: la fonte indicatori
scarica così, per ogni asset, anche le candele del timeframe breve e lungo. Con 34 asset le richieste superano il limite
di Hyperliquid, un rifiuto lascia la fonte assente e il ciclo non decide nulla.

## Fattori decisionali

- ADR `tipo-di-strategia-e-forza-relativa-deterministica`: le fonti di un flusso classico seguono la strategia.
- ADR `serie-di-un-timeframe-disattivabili-nella-fonte-indicatori`: `serie_breve` e `serie_lungo` a 0 non leggono le
  candele; tendenza su più giorni, dati a ore e valori correnti restano.

## Opzioni considerate

- La selezione delle fonti della strategia spegne le due serie. Pro: poche righe, usa parametri esistenti. Contro: i
  flussi classici già creati tengono le fonti che hanno finché la strategia non cambia.
- Riprovare e rallentare le richieste nell'adapter Hyperliquid. Pro: utile a ogni flusso. Contro: continua a scaricare
  dati che nessuno legge e allunga il ciclo.

## Esito della decisione

La selezione delle fonti di una strategia chiede sempre `serie_breve` 0 e `serie_lungo` 0, insieme ai parametri di ciò
che la strategia legge.

### Conseguenze

Un flusso classico creato prima ottiene le fonti nuove quando cambia un parametro della strategia. Il limite di richieste
dell'exchange resta per gli altri usi: un tentativo ripetuto è fuori da questa decisione.

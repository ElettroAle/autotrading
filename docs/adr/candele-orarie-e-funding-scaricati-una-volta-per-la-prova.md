# ADR candele-orarie-e-funding-scaricati-una-volta-per-la-prova — Dati e esecuzione della prova

- Stato: proposta (2 gennaio 2027)
- Requisiti: US 321 R4.2.2, US 324 R4.2.3, US 669 R7.3.1, Task 322, 323, 325
- Collegate: ADR prezzo-di-esecuzione-del-simulato-dal-libro-ordini-reale, funding-orario-del-conto-simulato-dai-tassi-reali
- Verifica: prove unitarie, integrazione dell'adapter Hyperliquid su risposte vere

## Contesto e problema

L'exchange conserva solo le ultime 5000 candele per intervallo (un'ora: circa 208 giorni), non ha un libro ordini
passato e risponde ai tassi di funding a pagine.

## Opzioni considerate

1. **Candele di un'ora e giornaliere e tassi di funding scaricati una volta all'avvio** della prova, tenuti in memoria.
2. Candele da un minuto: coprono solo tre giorni.
3. Richieste a ogni ciclo simulato: migliaia di richieste che tolgono il limite di frequenza ai flussi veri.

## Esito della decisione

Scelta: **opzione 1**.

- Mercato principale (mainnet), lo stesso delle fonti.
- Nessun nuovo tentativo (`.claude/rules/tech-hyperliquid.md`). Il limite di frequenza si rispetta distanziando le
  richieste in base al loro peso pubblicato dall'exchange (peso base più quello per numero di righe restituite),
  usando al più metà del limite di 1200 al minuto, così i flussi veri non ne risentono. Un rifiuto per troppe
  richieste fa fallire la prova con il motivo.
- Periodo: tutto nel passato, al più 180 giorni (il resto delle 208 serve alle medie di partenza); intervallo del
  flusso di almeno 60 minuti. Fuori da questi limiti la richiesta è rifiutata con il motivo.
- A ogni istante simulato si vedono solo candele chiuse entro quell'istante.
- Prezzo a mercato: apertura della prima candela dopo l'istante, con lo slippage a sfavore (R4.2.3). Il libro ordini
  non esiste nel passato.
- Dentro una candela: prima la liquidazione e lo stop loss, poi il take profit (ipotesi prudente); il prezzo è quello
  di attivazione, o l'apertura se la candela apre già oltre; poi funding orario al prezzo di chiusura, stop che segue
  il prezzo e ordini a limite (eseguiti se la candela supera il prezzo entro l'attesa del flusso).
- Commissioni e dimensioni minime: quelle di oggi dell'exchange.
- Universo automatico ricalcolato ogni lunedì del periodo con le candele giornaliere note allora, sugli asset
  quotati oggi: gli asset non più quotati mancano, e la prova lo dichiara.

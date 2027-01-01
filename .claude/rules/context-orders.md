---
paths:
  - "src/autotrading/*/orders/**"
  - "tests/**/orders/**"
  - "specs/E0-esecuzione-verificata/F0.3-esecuzione-degli-ordini/**"
---

# Contesto orders

## Glossario

- **Order**: richiesta di apertura o chiusura inviata all'exchange, con identificativo assegnato
  dalla piattaforma (`ClientOrderId`, il `cloid` dell'exchange) che la collega a chi l'ha generata.
- **Position**: esposizione aperta su un asset, `long` o `short`, con leva.
- **Slippage**: scostamento massimo di prezzo accettato; configurabile, predefinito 5%.
- **Execution outcome**: esito reale letto dall'exchange (prezzo, dimensione, commissioni), mai quello
  atteso (R0.3.4).

## Regole

- L'apertura non è un comando dell'utente: la usano la procedura di verifica e, in seguito, i flussi.
  L'utente può solo chiudere manualmente (R0.3.2).
- Leva massima e passo della dimensione dell'asset vengono dall'exchange; le regole di controllo e
  di arrotondamento stanno nel domain. La quantità si arrotonda per difetto, ma per eccesso di un passo quando un
  valore che rispetta il minimo dell'exchange scenderebbe sotto di esso (ADR 0066).
- Nessun nuovo tentativo automatico di un ordine rifiutato dall'exchange (R0.3.3). Nel ciclo un invio fallito per un
  errore temporaneo si ritenta con lo stesso `cloid`, dopo aver chiesto all'exchange se lo conosce (ADR
  errori-temporanei-ritentati-in-ogni-passo-del-ciclo); lo stesso vale per piazzamento, aggiornamento e cancellazione
  delle protezioni, e una cancellazione di un ordine che l'exchange non ha più vale come riuscita (ADR
  protezioni-ritentate-nel-ciclo).
- Su un asset condiviso un flusso apre e chiude la sua quota con un ordine della quantità chiesta, non reduce-only; le
  protezioni hanno la quantità della quota nella direzione della posizione, e le altre le sorveglia la piattaforma (ADR
  aperture-e-chiusure-di-un-flusso-sulla-sua-quota, stop-delle-quote-sull-exchange-e-sorvegliati). Vale quanto segue
  per gli asset di un solo flusso.
- La chiusura è reduce-only, totale o di una percentuale da 1 a 100 della posizione (`HeldPosition`, arrotondata ai
  passi dell'exchange), dal ciclo e dal comando manuale; la risposta dice se la posizione è chiusa tutta. Dopo una
  chiusura parziale eseguita le protezioni restano legate alla posizione ridotta; dopo una totale si cancellano (R5.4.1,
  ADR chiusura-parziale-in-percentuale).
- Il margine è quello scelto per il conto, isolato se nessuno lo cambia; un asset che l'exchange ammette solo
  isolato resta isolato (ADR margine-isolato-o-in-comune-scelto-per-conto, che supera in questa parte la 0095): il
  caso d'uso lo passa alla porta con la leva.

## Porte del contesto

Le porte dell'exchange sono divise fra lettura del mercato e operazioni del conto (ADR
exchange-simulato-con-porte-di-lettura-e-scrittura): `MarketReaderPort` (mercato e metadati degli asset, senza
l'accesso al conto), `OrderExchangePort` (posizione, leva, ordini e ricerca per identificativo, con l'accesso del conto),
`ProtectionExchangePort` (protezioni), riunite per exchange in `ExchangeConnection`; `OrderAccountPort`,
`OrderRepositoryPort`.
Gli ordini approvati di un ciclo arrivano da `flows` come `CycleOrdersPort` con elementi `ApprovedOrderPort`;
`ExecuteCycleOrdersUseCase` li invia e li segue (ADR 0098).

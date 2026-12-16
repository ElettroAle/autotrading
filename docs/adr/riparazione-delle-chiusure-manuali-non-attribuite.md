# ADR riparazione-delle-chiusure-manuali-non-attribuite — Migrazione una tantum che riporta al flusso le chiusure manuali rimaste senza flusso

- Stato: proposta (16 dicembre 2026)
- Requisiti: Bug 835; R1.6.3, R1.7.2
- Collegate: ADR riparazione-delle-chiusure-attribuite-a-un-altro-flusso (stesso schema), ADR 0063 (registro e totali
  dei flussi), ADR 0064, ADR riconciliazione-prima-di-togliere-un-asset-dal-flusso (che previene il caso)
- Verifica: prova

## Contesto e problema

Prima dell'ADR riconciliazione-prima-di-togliere-un-asset-dal-flusso, una posizione chiusa a mano e il suo asset tolto
dal flusso prima della riconciliazione lasciavano l'esecuzione della chiusura nel registro senza flusso. Su dev il 16
dicembre 2026 è successo con CRV su «Studio 14» e «Studio 16» (e con FET e TRX su «Studio 14»): il registro di ciascun
flusso aspetta ancora la posizione, i cicli si fermano con «posizione CRV diversa da quella del flusso» e i flussi non
si possono riprendere. Il caso è prevenuto; restano da sanare i dati già scritti.

## Fattori decisionali

- Decisione del proprietario (16 dicembre 2026, in chat): correzione una tantum, nessun comando nuovo.
- ADR riparazione-delle-chiusure-attribuite-a-un-altro-flusso: i dati sbagliati del registro si sanano con una
  migrazione Alembic di dati, generica, nella PR; mai a mano sul database.
- ADR 0063: totali del flusso = somma delle sue righe del registro.

## Opzioni considerate

1. **Migrazione Alembic di dati, generica**, in una transazione:
   1. riconosce le chiusure manuali rimaste senza flusso: ordini con origine «comando manuale», `flow_id` nullo,
      `reduce_only` vero, e una posizione chiusa in `closed_positions` dello stesso tenant, stesso conto e stesso asset,
      con motivo «comando manuale» e `closed_at` uguale all'`executed_at` dell'ordine; il flusso è quello della
      posizione chiusa; un ordine che corrisponde a più posizioni chiuse resta com'è;
   2. valorizza `orders.flow_id` di quegli ordini;
   3. riattribuisce al flusso dell'ordine le esecuzioni di `account_fills` di quegli ordini che oggi non hanno flusso;
   4. ricalcola `flow_totals` e `flow_position_totals` dei flussi toccati dalle righe del registro, con la stessa
      somma della migrazione precedente.
   - Pro: stesso schema già usato; nessun codice applicativo nuovo; su prod non trova righe.
   - Contro: codice di migrazione che vive una volta sola.
2. Comando dell'utente per riallineare un flusso: scartato dal proprietario.
3. Correzione a mano su dev: esclusa.

## Esito della decisione

Scelta: **opzione 1**. `downgrade` vuoto, con un commento che lo motiva. Se la migrazione precedente ha una funzione
di ricalcolo dei totali riusabile, si riusa invece di copiarla.

### Conseguenze

- Su dev, dopo il rilascio, «Studio 14» e «Studio 16» non aspettano più le posizioni chiuse a mano e ne hanno il PnL;
  il proprietario (o lo studio) conferma l'allarme di riconciliazione e riprende i flussi.
- Una chiusura manuale già attribuita a un flusso non cambia.

## Prove

- Test di integrazione della migrazione contro PostgreSQL (marker `integration`, gira nella pipeline): il caso di dev
  ricostruito (posizione aperta dal flusso, chiusura manuale senza flusso, asset tolto, esecuzione non attribuita) torna
  al flusso con i totali ricalcolati; una chiusura manuale già attribuita resta com'è; un ordine manuale senza posizione
  chiusa corrispondente resta senza flusso; una seconda esecuzione non cambia nulla.

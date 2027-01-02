# ADR sezione-prove-della-dashboard — Sezione «Prove», pensata prima per il telefono

- Stato: proposta (2 gennaio 2027)
- Requisiti: US 317 R4.2.1, US 326 R4.2.4, US 669 R7.3.1, Task 320, 327, 671
- Collegate: 0116 (dashboard solo sull'API), coda-delle-prove-nel-worker

## Contesto e problema

Le prove vanno avviate su un flusso esistente, seguite mentre girano, lette e confrontate, soprattutto dal telefono.

## Opzioni considerate

1. **Sezione propria più un pulsante nella pagina del flusso** (scelta del proprietario).
2. Solo una scheda nella pagina del flusso: le prove di flussi diversi non si confrontano.
3. Prove mescolate ai flussi veri nell'elenco dei flussi: si confondono con i risultati veri.

## Esito della decisione

Scelta: **opzione 1**. I testi dicono «prova», mai «replay».

- Voce di menu «Prove», percorso `/trials`; cartella `features/trials`.
- **Elenco**: pulsante «Nuova prova»; una scheda per prova con nome del flusso, rendimento in evidenza (verde o
  rosso), periodo e calo massimo, etichetta se ha modifiche; le prove in coda o in corso mostrano la barra di
  avanzamento, la frase «puoi chiudere la pagina» e l'annullamento; le fallite il motivo. Selezionando due o più prove
  compare in basso «Confronta».
- **Nuova prova**, una sola schermata: flusso; periodo a pulsanti (1 mese, 3 mesi, 6 mesi, date); soldi finti di
  partenza già compilati col capitale del flusso; «Cambia la strategia solo per la prova» chiuso, con la frase «Il
  flusso vero non viene toccato»; «Avanzate» con lo slippage. In fondo, sempre visibile, la stima (numero di cicli,
  costo IA) e «Avvia la prova».
- Dalla pagina del flusso il pulsante **«Prova sullo storico»** apre la stessa schermata col flusso già scelto; con un
  form modificato e non salvato la prova usa i valori del form.
- **Risultato**: etichetta «PROVA»; rendimento grande e «da X a Y, commissioni e funding compresi»; «Solo tenere
  BTC»; calo massimo, operazioni vinte, numero di operazioni, commissioni; grafico della prova contro BTC; schede
  Andamento, Posizioni, Cicli (con i motivi delle decisioni); «Riprova con modifiche», «Confronta», «Cancella» con
  conferma.
- **Confronto**: curve sovrapposte in percentuale e tabella delle cifre una colonna per prova; le curve sovrapposte
  già esistenti dei flussi offrono anche le prove concluse, marcate.
- Bersagli di tocco di almeno 44 px, azione principale in basso sul telefono, nessuno scorrimento orizzontale a 360 px.

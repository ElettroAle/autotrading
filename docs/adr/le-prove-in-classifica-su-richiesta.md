# ADR le-prove-in-classifica-su-richiesta — Le prove in classifica solo quando si chiedono, marcate

- Stato: proposta (2 gennaio 2027)
- Requisiti: US 326 R4.2.4, Task 327
- Collegate: 0135 (classifica calcolata nell'API), le-prove-sono-entita-proprie-del-contesto-flows

## Contesto e problema

Il requisito vuole le prove nella classifica accanto ai flussi veri, sempre riconoscibili e mai sommate ai conti.

## Opzioni considerate

1. **Parametro della classifica** che aggiunge le prove concluse, con una riga marcata.
2. Classifica separata delle prove: non le confronta con i flussi veri.
3. Prove sempre presenti: cambia la classifica di chi non le chiede.

## Esito della decisione

Scelta: **opzione 1**.

- La classifica (API e strumento MCP, stesso caso d'uso) accetta `include_trials`, falso se assente.
- Entrano solo le prove concluse. Ogni riga dice se è un flusso o una prova; la riga di una prova porta il suo
  identificativo, il nome del flusso e il periodo provato.
- Calo massimo e statistiche di una prova si misurano come quelli di un flusso; il rendimento parte dai soldi finti di
  partenza finché il periodo contiene l'inizio della prova (lo stesso numero di elenco e risultato), altrimenti dal primo
  punto del periodo; il periodo scelto per la
  classifica si applica anche alla curva della prova, e una prova senza punti nel periodo non compare.
- Nessuna somma dei conti legge le prove.
- Nella dashboard la classifica ha l'interruttore «Mostra anche le prove»; le righe delle prove hanno l'etichetta
  «PROVA» e aprono la prova.

# ADR scheda-totale-nella-pagina-del-conto — La vista complessiva è una scheda della pagina del conto

- Stato: proposta (1 gennaio 2027)
- Requisiti: US 908 R2.2.9, Task 915
- Collegate: ADR elenco-dei-conti-e-pagina-del-conto, vista-complessiva-del-conto-come-lettura-dalle-letture-registrate
- Supera in parte: ADR elenco-dei-conti-e-pagina-del-conto, dove le schede della pagina del conto sono quattro: con
  due o più flussi sono cinque
- Verifica: prove della dashboard

## Contesto e problema

La vista complessiva non deve cambiare le pagine esistenti.

## Opzioni considerate

1. **Scheda «Totale»** nella pagina del conto, solo con due o più flussi.
2. Una voce di menu a sé: un posto nuovo per dati che sono del conto.
3. Dentro la Panoramica: la appesantisce anche per chi ha un solo flusso.

## Esito della decisione

Scelta: **opzione 1** (confermata dal proprietario, che ha scelto il nome).

- Dopo «Panoramica»; con meno di due flussi non compare. Periodo, grafico e tabelle sono i componenti esistenti.
- Nella pagina del flusso la scritta «condiviso» porta alla riga dell'asset nella scheda.

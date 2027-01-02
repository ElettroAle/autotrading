# ADR le-prove-sono-entita-proprie-del-contesto-flows — Le prove hanno entità e tabelle proprie

- Stato: proposta (2 gennaio 2027)
- Requisiti: US 317 R4.2.1, US 669 R7.3.1, Task 318
- Collegate: ADR 0094, ADR 0135
- Verifica: scenari e prove unitarie, integrazione su PostgreSQL

## Contesto e problema

Una prova sullo storico ha cicli, equity e posizioni chiuse come un flusso, ma non usa conti né capitale vero.

## Fattori decisionali

- «Il replay non usa il conto né impegna capitale reale»; i risultati non si sommano mai ai conti (R4.2.4).
- Un contesto nuovo richiede il proprietario (CLAUDE.md): la prova sta in `flows`.

## Opzioni considerate

1. **Entità `Trial` (prova) del contesto `flows`, con tabelle proprie.**
2. Righe di `flows` marcate come prova: ogni elenco, quota, capitale libero, pianificatore e classifica che legge i
   flussi dovrebbe ricordarsi di escluderle.

## Esito della decisione

Scelta: **opzione 1**. La prova appartiene al tenant (RLS) e fotografa alla richiesta flusso, versione,
configurazione provata (anche con le modifiche non salvate: strategia, parametri, asset), periodo, capitale virtuale
e slippage. Stati: in coda, in esecuzione, conclusa, annullata, fallita; con l'avanzamento. Cicli, punti di equity e
posizioni chiuse della prova stanno in tabelle sue, cancellate con la prova. Nessuna scrittura su `flows`, `cycles`,
`equity_*`, `closed_positions`, `source_samples`, notifiche. I calcoli (statistiche, curva, rendimento) sono quelli
puri del dominio già usati dai flussi. Nel codice e nell'API il nome è `trial`; nei testi italiani «prova».

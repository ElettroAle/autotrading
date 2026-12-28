# ADR riparazione-delle-chiusure-doppie-fuori-dalla-piattaforma — Riparazione delle chiusure doppie già registrate

## Stato

proposta; la conseguenza «un flusso chiude una posizione per intero» sostituita dall'ADR
chiusura-parziale-in-percentuale (26 dicembre 2026)

## Requisiti

Bug 825; R1.7.2.

## Contesto

Prima della correzione dell'ADR chiusure-fuori-dalla-piattaforma-riconosciute-sulle-righe-del-registro alcune
posizioni chiuse dal ciclo sono entrate nello storico una seconda volta col motivo «chiusa fuori dalla piattaforma»
(Studio 2: cinque righe del 4 dicembre 2026). Lo storico e le statistiche dei flussi le contano. Una riparazione
dello stesso genere esiste già (`migrations/versions/0055_flow_closings_repair.py`).

## Fattori decisionali

- Ogni modifica dei dati persistiti passa da una migrazione Alembic versionata (`tech-sqlalchemy.md`): nessuna
  scrittura diretta sul database.
- Il doppione prende l'apertura con `FlowOpeningsPort.last_opening`, la stessa della chiusura vera: hanno lo stesso
  flusso, asset e istante di apertura.
- Il registro e i totali dei flussi non contengono i doppioni: la chiusura fuori non scrive righe del registro.
- Il criterio di riconoscimento non è scritto in nessuna regola: deciso qui.

## Decisione

- Una migrazione Alembic di soli dati cancella da `closed_positions` ogni riga col motivo della chiusura fuori dalla
  piattaforma per cui esiste, nello stesso tenant, un'altra riga dello stesso flusso e asset con lo stesso `opened_at`
  e un motivo diverso.
- La migrazione gira col ruolo delle migrazioni su tutti i tenant; il `downgrade` non ricrea le righe (i doppioni non
  sono dati).

## Alternative scartate

- Riconoscere i doppioni da risultato 0 e prezzo di chiusura uguale all'apertura: una chiusura fuori vera può avere
  risultato quasi nullo.
- Lasciare i doppioni e filtrarli in lettura: la regola vivrebbe in ogni vista e nelle statistiche.

## Conseguenze

- Storico e statistiche dei flussi colpiti tornano al numero vero di posizioni chiuse.
- Una chiusura fuori vera della stessa apertura dopo una chiusura parziale della piattaforma non esiste: un flusso
  chiude una posizione per intero (R1.4.4).

## Verifica

Test di integrazione della migrazione su PostgreSQL: due tenant con i loro doppioni, che lasciano storico e
statistiche dei flussi, una chiusura fuori vera che resta e una seconda esecuzione che non cambia nulla. La
riparazione è un fatto della migrazione, non di un caso d'uso: non ha uno scenario, che gira sui casi d'uso con gli
adapter finti (`.claude/rules/tests.md`).

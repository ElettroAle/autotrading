# ADR esecuzione-a-limite-nella-configurazione-del-flusso — Esecuzione a limite nella configurazione del flusso

## Stato

proposta

## Requisiti

R1.5.6; R1.1.1, R1.1.3.

## Contesto

Ogni ordine di un flusso parte a mercato. Il proprietario ha chiesto (10 dicembre 2026) che un flusso possa inviare a limite le aperture e le chiusure decise dall'agente, con un tempo di attesa oltre il quale il resto va a mercato. Serve dove tenere la scelta e come validarla.

## Fattori decisionali

- La configurazione del flusso è immutabile e versionata: ogni modifica accettata crea una versione nuova (`.claude/rules/context-flows.md`, R1.1.3).
- Le impostazioni facoltative del flusso hanno già una forma: `openings_resume` e le altre di F5.5 attraversano `domain/flows/flow_configuration.py`, `flow_setting.py`, `configuration_difference.py`, `flow_strategy.py`, il repository SQLAlchemy, l'API e le richieste MCP. La scelta nuova segue quella forma, senza un meccanismo proprio.
- Tutto configurabile, predefinito uguale a oggi (decisione del proprietario su F5.5).
- Le regole sui valori stanno nel domain; un rifiuto porta il motivo (ADR 0027).
- Scelte del proprietario del 10 dicembre 2026: predefinito 4 ore, mai oltre l'intervallo del ciclo.

## Decisione

- `domain/flows` ha `ExecutionMode` (`market` «a mercato», `limit` «a limite») e, nella configurazione del flusso, `execution` (predefinito `market`) e `limit_wait_minutes` (intero, senza valore quando l'esecuzione è a mercato).
- Con esecuzione a limite e tempo di attesa non dato vale il minore tra 240 minuti e l'intervallo del ciclo. Un tempo sotto 1 minuto è rifiutato con «il tempo di attesa è di almeno 1 minuto»; uno oltre l'intervallo del ciclo con «il tempo di attesa non supera l'intervallo del ciclo: N minuti». La stessa regola rifiuta una modifica dell'intervallo che scende sotto il tempo di attesa in vigore.
- Le due parti entrano in creazione, modifica, duplicazione, confronto tra versioni, esportazione e importazione della strategia, nelle risposte e nelle richieste dell'API e nelle richieste e viste MCP, come le altre impostazioni del flusso. Una versione salvata prima di questa decisione si legge come «a mercato».
- Migrazione Alembic: due colonne nella tabella delle versioni, `execution` non nulla con predefinito `market`, `limit_wait_minutes` nullable.
- Questa decisione non cambia l'invio degli ordini: lo fanno le ADR ordine-a-limite-in-attesa-registrato-dalla-piattaforma e ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti.

## Alternative scartate

- Scelta per installazione o per conto: il costo e l'urgenza dell'esecuzione sono della strategia, quindi del flusso.
- Scelta per singola decisione dell'agente: mette un parametro di esecuzione nel formato di risposta del modello; fuori dalla richiesta.
- Tempo di attesa senza tetto: un ordine vivrebbe oltre il ciclo successivo, che deciderebbe su una posizione ancora da formare.

## Conseguenze

- Finché le altre due decisioni non sono integrate, un flusso «a limite» invia ancora a mercato: la scelta è salvata ma senza effetto.
- La dashboard mostra i campi con R1.5.7.

## Verifica

Scenari «Un flusso nasce con esecuzione a mercato», «Esecuzione a limite con il tempo di attesa predefinito», «Il tempo di attesa predefinito non supera l'intervallo del ciclo», «Tempo di attesa non ammesso», «Intervallo del ciclo ridotto sotto il tempo di attesa» di R1.5.6; unit test del domain; test di integrazione del repository sulle due colonne.

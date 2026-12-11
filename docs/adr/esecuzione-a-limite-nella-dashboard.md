# ADR esecuzione-a-limite-nella-dashboard — Esecuzione a limite nella dashboard

## Stato

proposta

## Requisiti

R1.5.7; R1.5.6, R2.5.2, R5.5.4.

## Contesto

L'API e gli strumenti MCP espongono già l'esecuzione del flusso (`execution` con `mode` e `limit_wait_minutes`) e gli ordini in attesa nello stato del flusso (ADR esecuzione-a-limite-nella-configurazione-del-flusso, ADR ordine-a-limite-in-attesa-registrato-dalla-piattaforma). La dashboard non mostra né l'una né gli altri.

## Fattori decisionali

- La dashboard parla solo con l'API e non ha logica di business che l'API non esponga (ADR 0116).
- Direttiva del proprietario del 16 novembre 2026: approccio che segua le regole architetturali, componenti riusabili dove possibile.
- Ogni campo di configurazione ha il pulsante di informazioni; i testi di tutti i campi del modulo del flusso stanno in un solo punto della dashboard, `features/flow-editor/utils/field-info.ts` (ADR informazioni-sui-campi-di-configurazione); una scelta da elenco usa il campo condiviso (ADR 0153).
- I campi opzionali della configurazione del flusso stanno ciascuno in un componente proprio di `features/flow-editor/components` (`trailing-stop-fields.tsx`, `consecutive-loss-fields.tsx`), usato da creazione e modifica attraverso `flow-form.tsx`.
- Il confronto fra versioni elenca le parti della configurazione in `features/flow-versions/utils/configuration-rows.ts`.
- Nessuna duplicazione (CLAUDE.md).

## Decisione

- Configurazione: un componente `execution-fields.tsx` in `features/flow-editor/components`, montato in `flow-form.tsx`: campo «Esecuzione» col campo di scelta condiviso («A mercato», «A limite») e, solo con «A limite», campo «Tempo di attesa (minuti)» col valore predefinito che l'API restituisce. Pulsante di informazioni su entrambi, coi testi in `field-info.ts` (`FLOW_FIELD_INFO`) come per gli altri campi del modulo.
- Il rifiuto dell'API sul campo `execution.limit_wait_minutes` si mostra accanto al campo con lo stesso meccanismo degli altri rifiuti per campo del modulo.
- Ordini in attesa: componente `waiting-orders.tsx` in `features/flow-positions/components`, nella pagina del flusso sotto le posizioni aperte, con la tabella condivisa già usata da `open-positions.tsx`: asset, lato, apertura o chiusura, prezzo, quantità, quantità eseguita, scadenza. Legge `waiting_orders` dalla stessa lettura dello stato del flusso che alimenta le posizioni aperte: nessuna chiamata nuova. Senza ordini il componente non rende nulla.
- Storico: la risposta dello storico degli ordini espone il prezzo limite dell'ordine (assente per un ordine a mercato). `order-history-table.tsx` mostra la colonna «Esecuzione»: «A limite» col prezzo, oppure «A mercato». Un ordine concluso parte a limite e parte a mercato compare come due righe dello stesso asset, ciascuna con la propria quantità eseguita: nessuna aggregazione nella dashboard.
- Confronto fra versioni: `configuration-rows.ts` elenca esecuzione e tempo di attesa come le altre parti.
- Strumenti MCP: creazione, modifica e lettura dello stato espongono già esecuzione e ordini in attesa; questa consegna ne scrive gli scenari e colma ciò che manca, senza strumenti nuovi.

## Alternative scartate

- Una pagina propria degli ordini in attesa: sono pochi e vivono al più quanto un ciclo, stanno accanto alle posizioni.
- Aggregare nella dashboard le due parti di un ordine in una riga: sarebbe logica di business fuori dall'API.

## Conseguenze

- Lo storico degli ordini ha una colonna in più; gli ordini precedenti a R1.5.6 risultano «A mercato».
- `dashboard/openapi.json` e `api-schema.d.ts` si rigenerano per il prezzo limite nello storico.

## Verifica

Scenari di R1.5.7; test Vitest dei componenti nuovi e di quelli toccati; unit test dell'API per il prezzo limite nello storico e degli strumenti MCP.

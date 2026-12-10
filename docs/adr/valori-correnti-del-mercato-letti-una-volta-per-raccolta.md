# ADR valori-correnti-del-mercato-letti-una-volta-per-raccolta — Valori correnti del mercato letti una volta per raccolta

## Stato

proposta

## Requisiti

R5.5.8; R1.3.3, R1.3.4.

## Contesto

`MarketDataPort.snapshot(asset)` è realizzato da `HyperliquidMarketDataAdapter` con una richiesta `metaAndAssetCtxs`, che risponde con i valori di tutti gli asset dell'exchange e pesa 20 punti nel limite di 1200 al minuto. La fonte indicatori e i pivot la fanno una volta per asset: 34 asset, 680 punti per avere 34 volte la stessa risposta.

## Fattori decisionali

- Una cache è un decorator della stessa porta, in `adapters/outbound/process_memory/`, montato dalla composition, con lo stato creato una volta dalla composition e le scadenze misurate con un orologio monotono passato come funzione (CLAUDE.md; `.claude/rules/tech-process-memory.md`; ADR cache-delle-letture-del-conto-come-decorator-in-memoria).
- Un errore della porta decorata passa invariato e non si salva.
- I valori correnti sono dati pubblici del mercato, uguali per ogni tenant: la chiave non porta il tenant.
- Le posizioni si valutano sui prezzi dell'exchange del conto, non su quelli delle fonti (regole operative dell'agente): un prezzo della fonte vecchio di qualche secondo non tocca ordini né rischio.
- La durata non è scritta in nessuna regola: decisa qui.

## Decisione

- `MarketDataPort` ha il metodo `snapshots()`: i valori correnti di tutti gli asset dell'exchange per nome, da una sola lettura. `snapshot(asset)` resta, e l'adapter Hyperliquid lo realizza su `snapshots()`; un asset che l'exchange non elenca è `SourceUnavailableError` come oggi.
- `ProcessMemoryMarketDataAdapter` in `process_memory/` decora `MarketDataPort`: tiene la risposta di `snapshots()` per 30 secondi (`_ProcessMemorySettings`) dall'istante in cui è arrivata e risponde a `snapshot(asset)` da quella; ogni altro metodo passa alla porta decorata. Un lock protegge l'archivio dalle letture parallele di un asset.
- La composition lo monta nel `worker` e dove la prova di una fonte legge il mercato; lo stato è uno per processo.

## Alternative scartate

- Tenere la risposta dentro l'adapter Hyperliquid: una cache non vive nell'adapter della tecnologia.
- Passare i valori correnti di tutti gli asset dal caso d'uso della raccolta al lettore: la porta del lettore riceve un asset alla volta e serve anche ai pivot e alla prova di una fonte.
- Durata più lunga: i valori correnti accompagnano le candele chiuse, oltre mezzo minuto direbbero un prezzo non più di adesso.

## Conseguenze

- Una raccolta su 34 asset fa una richiesta dei valori correnti invece di 34; flussi diversi nello stesso mezzo minuto la condividono.
- Il prezzo che l'agente legge dalla fonte può avere fino a 30 secondi.

## Verifica

Scenari «Valori correnti chiesti una sola volta per raccolta» e «Valori correnti riletti dopo la scadenza» di R5.5.8; unit test del decorator con orologio finto.

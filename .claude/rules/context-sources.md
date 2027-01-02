---
paths:
  - "src/autotrading/*/sources/**"
  - "tests/**/sources/**"
  - "specs/E1-flussi-autonomi/F1.3-fonti-dati/**"
  - "specs/E4-replay-e-analisi/F4.1-fonti-ad-adapter-configurabili/**"
---

# Contesto sources

Le fonti dati che l'agente riceve nel contesto.

## Glossario

- **Source**: informazione per il ciclo, con nome, descrizione e parametri, nel catalogo del domain: indicatori,
  pivot, forecast, sentiment, notizie, whale, volumi, social (R1.3.1, R4.1.1; ADR fonte-whale-con-adapter-arkham, ADR
  fonte-volumi-con-adapter-binance, ADR fonte-social-con-adapter-lunarcrush).
- **Source adapter**: chi offre una fonte da un sistema esterno e si dichiara da sé
  (`SourceAdapterDeclaration`): nome, descrizione, parametri propri, campi di configurazione (nessuno = «nessuna
  configurazione necessaria») e disponibilità dello storico. Ogni fonte ha almeno un adapter; il catalogo
  (`SourceCatalog`) è composto in application da `ListSourcesUseCase` con le dichiarazioni delle porte
  (ADR fonti-con-adapter-dichiarati).
- **Per-asset source**: si interroga per ogni asset del flusso (indicatori, pivot, forecast, volumi, social).
  **Market source**: riguarda l'intero mercato e compare una sola volta nel contesto (sentiment, notizie, whale).
- **Source parameter**: parametro con valore predefinito e valori ammessi, dichiarato dal catalogo.
- **Weight**: intero da 1 a 10, predefinito 5, per adapter scelto di una fonte attiva del flusso (R1.3.2,
  R4.1.1).
- **Sample**: valore raccolto, con fonte, adapter, asset se per asset, istante di riferimento del dato, istante
  di raccolta, ciclo e flusso (R1.3.8, R4.1.1).
- **Absent source**: fonte che nel ciclo non ha risposto in tempo o ha risposto con un errore (R1.2.5).

## Regole

- Ogni porta di lettura di una fonte chiede all'adapter `declaration()`, statica e senza rete; una dichiarazione
  si scrive solo in `adapters/outbound/`, e i nomi degli adapter non compaiono in domain, application o
  `bootstrap.py`. Un adapter nuovo di una fonte esistente si aggiunge con la sua cartella e la sua dichiarazione,
  passato da `bootstrap.py`, senza toccare il catalogo né chi compone il contesto (ADR fonti-con-adapter-dichiarati).
- I parametri ammessi per un adapter sono quelli della fonte più quelli propri dell'adapter.
- I calcoli (indicatori, pivot) sono regole del domain, sui dati di mercato pubblici di Hyperliquid della rete
  reale, qualunque sia la rete del conto del flusso: gli adapter di mercato delle fonti si compongono per la rete
  reale (ADR prezzo-di-mercato-dichiarato-dall-exchange: le posizioni si valutano coi prezzi dell'exchange del conto).
- Sentiment: una fonte con due adapter (decisione del proprietario del 15/11/2026, che supera la divisione in
  due fonti di ADR 0033): Crypto Fear & Greed Index di alternative.me e CMC Crypto Fear and Greed Index di
  CoinMarketCap, entrambi dagli endpoint pubblici senza chiave; un flusso può sceglierli entrambi, ciascuno col suo
  peso (ADR fonti-con-adapter-dichiarati).
- Le fonti dei flussi salvate prima degli adapter passano al nuovo modello con una sola corrispondenza,
  nell'adapter SQLAlchemy, usata dalla migrazione e dalla lettura delle versioni passate; la strategia esportata ne
  tiene una copia identica (ADR migrazione-delle-fonti-al-modello-ad-adapter).
- Notizie: feed RSS di CoinDesk, Cointelegraph e Decrypt; un feed che non risponde si salta, la fonte
  manca solo se nessun feed risponde. La scelta per età e numero è una regola del domain (ADR 0034).
- Forecast: previsione con Prophet nel servizio `forecaster` (ADR 0107, che supera l'ADR 0043), sullo storico dei
  prezzi dell'exchange; orizzonti come lista libera di minuti da 15 a 43200 (30 giorni), predefiniti 15 e 60, quelli
  di almeno un giorno sulle candele giornaliere (ADR orizzonti-lunghi-del-forecast, ADR
  parametri-delle-fonti-come-liste-libere); ogni previsione si registra e riceve il prezzo effettivo allo scadere;
  lo storico più corto della profondità si dichiara.
- Indicatori e pivot: dati di mercato pubblici di Hyperliquid (`MarketDataPort`), solo candele chiuse; timeframe
  breve = intervallo di ciclo, o l'intervallo di candela più fine sotto di esso; lungo = 4 ore; pivot sulle giornate
  UTC chiuse precedenti, una serie per ogni valore di `pivot_giorni` (predefinito 1, il solo giorno di ieri), e
  posizione del prezzo rispetto ai livelli (ADR 0057, 0058, ADR parametri-delle-fonti-come-liste-libere).
- Una fonte esterna che non risponde produce un errore tipizzato della porta; il ciclo la tratta come
  assente, mai come errore del ciclo.
- I parametri non indicati assumono il predefinito del catalogo; un valore fuori dai valori ammessi rende
  la configurazione del flusso non valida.
- Raccolta: `CollectSourceUseCase` legge un adapter di una fonte attiva per ogni asset del flusso (o una volta,
  se di mercato) con il lettore registrato per fonte e adapter, e registra ogni valore con i suoi istanti (ADR 0048,
  0049, ADR fonti-con-adapter-dichiarati).

- Replay (R4.2.1, R4.2.2, ADR prove-dei-flussi-discrezionali): in una prova `CollectReplaySourceUseCase` dà per ogni
  asset i valori che un ciclo vero del flusso ha registrato per quell'istante (`samples_of_instant`: l'ultimo ciclo
  previsto entro un intervallo prima, raccolto non oltre la puntualità), altrimenti quelli dello storico dell'adapter,
  senza ciò che il passato non conserva (`SourceSample.as_known_in_the_past`). Senza registrazioni né storico la fonte
  è assente con «storico non disponibile». Nulla si registra.

## Porte del contesto

Porta comune delle fonti, catalogo, repository dei campioni e delle previsioni, candele e dati di mercato
dall'exchange (`PriceHistoryPort`, `MarketDataPort`), registro delle previsioni (`ForecastRepositoryPort`), campioni
registrati riletti dalle prove (`RecordedSamplesPort`), storico di un fornitore di sentiment (`SentimentHistoryPort`).

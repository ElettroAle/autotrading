# ADR letture-di-mercato-di-un-asset-in-parallelo — Letture di mercato di un asset in parallelo nella fonte indicatori

## Stato

proposta

## Requisiti

Bug «La fonte indicatori non risponde entro l'attesa del ciclo sui flussi con molti asset»; R1.3.3, R1.2.5, R5.1.6, R5.5.4.

## Contesto

`ReadIndicatorsUseCase` legge per ogni asset fino a quattro serie di candele (timeframe breve, timeframe lungo, giornaliere del trend, orarie dei dati di regime) e i valori correnti, una chiamata dopo l'altra; `CollectSourceUseCase` legge gli asset uno dopo l'altro. Con 34 asset sono 136 richieste in sequenza. Misurato il 10 dicembre 2026 contro l'endpoint pubblico di Hyperliquid, con le stesse richieste: 64,6 secondi, nessun rifiuto (136 risposte 200, nessun 429). L'attesa di una fonte in un ciclo è al più 60 secondi (R1.2.5, `LONGEST_SOURCE_WAIT`): la fonte resta assente dal ciclo con «nessuna risposta entro 60 secondi», quattro cicli su quattro sul flusso «Studio 14» il 9 dicembre 2026, e a volte sui flussi con 24 asset.

## Fattori decisionali

- L'attesa di una fonte è una regola del requisito R1.2.5: non si allunga.
- Domain e application non usano thread; i thread si avviano solo in `adapters/outbound/threads/` (`.claude/rules/tech-threads.md`).
- Il contesto che usa una capacità dichiara la propria porta nel suo `ports.py` (CLAUDE.md, «Niente ponti tra contesti»): le chiamate parallele del ciclo sono una porta di `flows`, la fonte ne dichiara una sua.
- `ReadForecastUseCase` scrive le previsioni sul repository durante la lettura, con la sessione del database della richiesta: leggere in parallelo gli asset di una fonte qualunque porterebbe una sessione in più thread. Le letture di `MarketDataPort` non toccano il database.
- `HyperliquidSdkAdapter` costruisce un client nuovo a ogni uso proprio perché la sessione HTTP non si condivide tra thread (ADR metadati-di-mercato-hyperliquid-riusati-dal-client-unico): chiamate parallele dello stesso adapter sono già previste.
- Nessuna regola scritta copre la scelta di dove mettere il parallelismo: decisa qui.

## Decisione

Le letture di mercato di un asset partono insieme; gli asset restano in sequenza.

- `application/sources/ports.py` dichiara `ParallelReadsPort`, con il solo metodo `read_all`: riceve le letture per nome (`Mapping[str, Callable[[], R]]`), le esegue insieme, attende che finiscano tutte e restituisce i risultati per nome. Se una lettura solleva un errore del progetto, `read_all` lo solleva: il primo nell'ordine dei nomi ricevuti. Non ha un'attesa propria: quella del ciclo resta l'unica (R1.2.5), e ogni chiamata all'exchange ha già il suo timeout.
- `adapters/outbound/threads/` la realizza con `ThreadPoolParallelReadsAdapter`: un pool per chiamata, un thread per lettura, chiuso quando tutte hanno risposto.
- `ReadIndicatorsUseCase` riceve la porta nel costruttore e chiede in un solo gruppo le serie di candele che il flusso ha scelto e i valori correnti; il calcolo dei valori resta com'è, sugli stessi dati. Le serie non scelte (trend su più giorni, dati di regime a ore) non entrano nel gruppo.
- `readers_of` riceve la porta e la passa al lettore degli indicatori; `bootstrap.py` la collega per i cicli e per la prova di una fonte.
- La forma dei tipi con cui il caso d'uso tiene insieme candele e valori correnti nel gruppo è un dettaglio di chi sviluppa.

Con cinque letture insieme per asset, 34 asset costano circa 34 volte la durata di una richiesta (misurata 0,47 secondi): intorno a 16 secondi invece di 65.

## Alternative scartate

- Allungare l'attesa della fonte oltre 60 secondi: cambia la regola del requisito R1.2.5 e sposta il limite senza toglierlo.
- Leggere in parallelo gli asset in `CollectSourceUseCase`: porterebbe in più thread anche i lettori che scrivono sul database (previsioni).
- Una cache delle candele chiuse tra un ciclo e l'altro: non toglie richieste a un flusso giornaliero, dove a ogni ciclo ogni serie ha candele nuove.
- Leggere una sola volta per raccolta i valori correnti di tutti gli asset (la risposta dell'exchange li contiene tutti): toglie un quarto delle richieste ma non basta da sola, e chiede una cache come decorator; resta possibile dopo.

## Conseguenze

- Una fonte indicatori con 34 asset risponde entro l'attesa del ciclo; il margine scende al crescere degli asset (circa 120 asset al ritmo misurato).
- Verso l'exchange partono fino a cinque richieste insieme per flusso invece di una; il peso complessivo delle richieste non cambia.
- Un thread per lettura vive al più il timeout della chiamata all'exchange.

# ADR candele-di-mercato-condivise-fra-i-cicli-concorrenti — Candele di mercato condivise fra i cicli concorrenti

## Stato

proposta

## Requisiti

Bug 819; R1.3.3, R5.5.8.

## Contesto

Il 12 dicembre 2026 alle 11:49 UTC sette flussi di studio hanno avviato il ciclo nello stesso minuto; cinque leggono
24 o 34 asset con la fonte indicatori. Il ciclo di «Studio 11» (3 asset), partito alle 11:49:56, ha registrato la
fonte indicatori assente («fonte non raggiungibile: dati di mercato di Hyperliquid»); quello di «Studio 9», partito
cinque secondi prima, l'ha ricevuta. Ogni lettura di candele è una richiesta `candleSnapshot` all'endpoint info di
Hyperliquid, che pesa almeno 20 punti nel limite di 1200 al minuto per indirizzo IP: flussi diversi sugli stessi asset
chiedono le stesse candele, ognuno per sé, e insieme superano il limite. `ProcessMemoryMarketDataAdapter` condivide
già i valori correnti (`snapshots()`), ma passa ogni lettura di candele alla porta decorata.

## Fattori decisionali

- Una cache è un decorator della stessa porta in `adapters/outbound/process_memory/`, con lo stato creato una volta
  dalla composition, un lock contro le richieste concorrenti, le scadenze su un orologio passato come funzione e le
  voci scadute tolte alla scrittura; un errore della porta decorata passa invariato e non si salva
  (`.claude/rules/tech-process-memory.md`; ADR cache-delle-letture-del-conto-come-decorator-in-memoria; ADR
  valori-correnti-del-mercato-letti-una-volta-per-raccolta).
- Le candele sono dati pubblici del mercato, uguali per ogni tenant: la chiave non porta il tenant (stessa ADR).
- La porta restituisce solo candele chiuse, cioè con chiusura prima di `now` (ADR 0057). Ogni candela di Hyperliquid
  chiude su un multiplo del proprio intervallo dall'epoca UTC, e ogni intervallo oltre l'ora chiude allo scoccare di
  un'ora: dentro lo stesso passo di `min(intervallo, 60 minuti)` l'insieme delle candele chiuse non cambia.
- `.claude/rules/tech-hyperliquid.md` vieta il nuovo tentativo: la correzione riduce le richieste e non ritenta.
- Le letture parallele degli asset di una raccolta restano parallele (ADR letture-di-mercato-di-un-asset-in-parallelo):
  il lock non serializza letture di chiavi diverse.
- La forma della chiave non è scritta in nessuna regola: decisa qui.

## Decisione

- `ProcessMemoryMarketDataAdapter.candles(asset, timeframe, count, now)` risponde da un archivio delle candele,
  privato della cartella (`_MarketCandlesStore`), con chiave asset, minuti dell'intervallo, numero di candele e passo
  di `now`: l'inizio del passo di `min(intervallo, 60)` minuti che contiene `now`, contato dall'epoca UTC.
- Una voce vale finché il passo della sua chiave è quello di `now`; le voci di passi trascorsi si tolgono alla
  scrittura.
- Due letture della stessa chiave che arrivano insieme attendono una sola risposta della porta decorata: un lock per
  chiave, preso sotto un lock breve dell'archivio. Letture di chiavi diverse non si attendono.
- Un errore della porta decorata passa invariato, non si salva e libera la chiave: la lettura successiva chiede di
  nuovo.
- La composition crea l'archivio delle candele accanto a quello dei valori correnti, uno per processo, con lo stesso
  orologio dove serve.

## Alternative scartate

- Nuovo tentativo con attesa sul 429 nell'adapter Hyperliquid: lo vieta `tech-hyperliquid.md`; il Task «Nuovo
  tentativo con attesa sul limite temporaneo di Hyperliquid» resta accantonato in attesa del proprietario.
- Chiave sul minuto di `now`: condivide solo i cicli dello stesso minuto, mentre i cicli dei flussi di studio si
  distribuiscono su più minuti della stessa ora.
- Durata fissa in secondi come per i valori correnti: una candela che chiude durante la validità resterebbe fuori,
  e la risposta non sarebbe più quella della porta.
- Sfalsare gli orari dei cicli dei flussi: è un'operazione sui flussi, non corregge la piattaforma.

## Conseguenze

- Flussi sugli stessi asset con la stessa serie, nella stessa ora per gli intervalli orari e oltre, fanno una sola
  richiesta di candele per asset: sette cicli concorrenti su 34 asset pesano quanto uno.
- La risposta è identica a quella della porta decorata: nessun dato vecchio.
- L'archivio tiene al più le chiavi del passo corrente: pochi kilobyte per asset.

## Verifica

Scenari del Bug 819 come blocco Regola sotto R1.3.3; unit test del decorator con orologio finto e con letture
concorrenti della stessa chiave.

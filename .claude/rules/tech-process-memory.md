---
paths:
  - "src/autotrading/adapters/outbound/process_memory/**"
  - "tests/unit/adapters/process_memory/**"
---

# Adapter in uscita: memoria del processo

- Il sistema integrato è la memoria del processo: archivi in RAM, persi al riavvio. Nessuna libreria esterna.
- Una cache è un decorator della porta che decora: la dichiara tra le basi e la riceve nel costruttore, e un errore
  della porta decorata passa invariato e non si salva (ADR cache-delle-letture-del-conto-come-decorator-in-memoria).
- `ProcessMemoryAccountActivityAdapter` decora `AccountActivityPort` nei processi `api` e `mcp`, ciascuno col suo
  archivio, legato al tenant della richiesta: una lettura del conto resta valida 10 secondi (`_ProcessMemorySettings`)
  dall'istante in cui è arrivata; chiave tenant e conto, così tenant e conti diversi non condividono letture. Il
  `worker` non la monta: i cicli leggono sempre l'exchange (Bug 635).
- Nel `worker` i decorator delle sei notifiche di flusso dei passi del ciclo (posizione aperta, ordine rifiutato,
  posizione chiusa, aperture sospese, apertura ridotta, apertura bloccata) le trattengono in
  `ProcessMemoryCycleNoticesAdapter`, che realizza `CycleNoticesPort.release()`: `RunCycleUseCase` le consegna come
  ultimo passo, dopo registro ed equity. La composition la crea per ogni ciclo, quindi due cicli non condividono
  notifiche (ADR notifiche-del-ciclo-dopo-lo-stato-registrato).
- `ProcessMemoryMarketDataAdapter` decora `MarketDataPort` nel `worker`: tiene 30 secondi (`_ProcessMemorySettings`) i
  valori correnti di tutti gli asset letti con `snapshots()` e risponde da quelli a `snapshot(asset)` (ADR
  valori-correnti-del-mercato-letti-una-volta-per-raccolta); tiene le candele lette finché non ne chiude una nuova
  dell'intervallo (passo dall'epoca UTC), così i cicli che le leggono insieme le chiedono una volta (Bug 819, ADR
  candele-di-mercato-condivise-fra-i-cicli-concorrenti); ogni altro metodo passa alla porta decorata. Dati pubblici
  del mercato: la chiave non porta il tenant.
- Le prove sullo storico nel `worker` (ADR la-prova-esegue-il-grafo-del-ciclo-con-porte-simulate) hanno qui, per
  ciascuna prova: l'exchange in memoria (`ProcessMemoryTrialExchangeAdapter`), il mercato del passato fino all'istante
  simulato con le sue letture in sequenza (`ProcessMemoryTrialMarketDataAdapter`, `ProcessMemoryTrialReadsAdapter`),
  ciò che una prova non fa (notifiche, ordini in attesa, registro del conto, cicli e previsioni,
  `trial_silence.py`) e `ProcessMemorySentimentHistoryAdapter`, decorator di `SentimentHistoryPort` che chiede lo
  storico al fornitore una volta per prova, anche quando più istanti lo chiedono insieme.
- Gli archivi sono privati della cartella, uno per processo (quello dello storico del sentiment uno per prova),
  creati dalle funzioni di `composition.py`:
  `process_memory_adapters()` restituisce la funzione che decora la lettura del conto per un tenant,
  `process_memory_market_data_adapters()` decora i dati di mercato, `process_memory_cycle_notices_adapters()` crea le
  notifiche trattenute di un ciclo. Ogni archivio ha un lock contro le richieste concorrenti e le voci scadute si
  tolgono alla scrittura.
- Le scadenze si misurano con un orologio monotono passato come funzione: nei test un orologio finto, mai un'attesa.

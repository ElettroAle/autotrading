---
paths:
  - "src/autotrading/adapters/outbound/json/**"
  - "tests/unit/adapters/json/**"
---

# Adapter in uscita: registro del ciclo in JSON

- La cartella contiene `JsonCycleJournalAdapter` (ADR 0099): descrive come dati JSON ciò che ogni passo del ciclo ha
  prodotto e la chiamata al modello di una decisione fallita (R1.7.1, R1.4.6); per un flusso classico, al posto della
  risposta del modello, la «Decisione della strategia» (R7.1.1).
- Solo la libreria standard: nessuna libreria esterna. `json_document` converte i tipi del ciclo (dataclass, mappe,
  sequenze, enum, istanti, `Decimal`, `UUID`) senza perdere precisione: i `Decimal` diventano testi, mai `float`.
- Nel registro viaggiano solo i tipi del ciclo: nessuno porta una credenziale o una chiave di un fornitore.
- Il catalogo dei modelli non è più un file JSON: viene dalla mappa dei modelli della libreria LiteLLM (ADR 0148).

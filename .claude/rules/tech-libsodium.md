---
paths:
  - "src/autotrading/adapters/outbound/libsodium/**"
  - "tests/unit/adapters/libsodium/**"
  - "tests/integration/libsodium/**"
---

# Adapter in uscita: libsodium

- PyNaCl, importato solo in questa cartella. Cifratura asimmetrica con `SealedBox` (ADR 0007).
- Ogni sealer riceve dal costruttore la chiave pubblica, la sua versione e il tenant della richiesta, a cui è legato;
  `SodiumCredentialOpenerAdapter` riceve le chiavi private per versione, lette da file montati in sola lettura.
  **Mai variabili d'ambiente.**
- Il testo in chiaro cifrato delle credenziali di un conto contiene tenant, conto e i campi delle credenziali col nome
  che l'exchange dichiara (ADR 0158); l'opener rifiuta un testo il cui tenant o conto non coincide con quello
  richiesto.
- Il risultato salvato porta sempre la versione della chiave usata; l'opener sceglie la chiave
  privata in base a quella versione.
- I permessi di ciascuna identità sono in `docs/architecture.md` §8.2: `api` riceve solo il sealer,
  il `worker` l'opener.
- Le eccezioni di PyNaCl si traducono negli errori del contratto della porta.
- Con la stessa chiave pubblica e lo stesso schema (tenant nel testo in chiaro, rifiutato dall'opener se non
  coincide): `SodiumProviderKeySealerAdapter` sigilla le chiavi dei fornitori IA, con fornitore e campi della chiave
  (ADR 0029, ADR 0159); `SodiumSourceSecretsSealerAdapter` i segreti degli adapter delle fonti, con l'adapter (ADR
  credenziali-degli-adapter-delle-fonti); `SodiumMailPasswordSealerAdapter` la password del server di posta del
  tenant (ADR server-di-posta-per-tenant). Ciascuno ha il suo opener nel solo `worker`.
- Le credenziali in chiaro e le chiavi non compaiono in log, errori o repr.
- Ogni apertura, riuscita o rifiutata, si registra nel logger `autotrading.credentials` con scopo, tenant, conto o
  fornitore, versione della chiave ed esito; mai il segreto (ADR 0102).

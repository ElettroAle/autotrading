# ADR exchange-della-rete-nella-piattaforma-finta-della-dashboard — Exchange della rete nella piattaforma finta della dashboard

- Stato: proposta (28 dicembre 2026)
- Requisiti: Bug 874; R2.3.1, R2.3.4, R2.3.10
- Collegate: ADR hyperliquid-testnet-come-adapter-dedicato, ADR test-della-dashboard-deterministici
- Verifica: prova

## Contesto e problema

Dall'ADR hyperliquid-testnet-come-adapter-dedicato la rete la decide l'exchange del conto: «Hyperliquid» è la rete
reale, «Hyperliquid Testnet» la rete di test. La piattaforma finta della dashboard (`dashboard/src/testing/mocks/
platform.ts`) ha invece un solo exchange con una rete impostabile (`configureExchangeNetwork`, `exchangeNetwork`), e i
passi di R2.3.1, R2.3.4 e R2.3.10 dicono «exchange configurato sulla rete di test/reale». Le prove girano su un modello
che il prodotto non ha più.

## Esito della decisione

- La piattaforma finta espone gli exchange come li dà l'API (`GET /exchanges` e i conti): «Hyperliquid» sulla rete
  reale, «Hyperliquid Testnet» sulla rete di test, il simulato; ogni conto ha il suo exchange e la rete viene da quello.
  `configureExchangeNetwork` e lo stato della rete unica spariscono.
- I passi diventano: «che l'exchange "Hyperliquid Testnet" è sulla rete di test "testnet"», «che "anna" ha il conto
  "test-1" sull'exchange "Hyperliquid Testnet"», «che … su un exchange della rete reale», «che il flusso … è assegnato a
  un conto su un exchange della rete reale/di test»; le step definition seguono. Il comportamento verificato resta lo
  stesso; le narrative non cambiano. Sulla board si riallineano i criteri di accettazione delle tre User Story.

## Conseguenze

- Solo prove della dashboard e `.feature`; nessun cambio di produzione.

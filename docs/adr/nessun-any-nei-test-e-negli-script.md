# ADR nessun-any-nei-test-e-negli-script — Nessun typing.Any nei test e negli script della pipeline

- Stato: proposta (28 dicembre 2026)
- Requisiti: Bug 871
- Collegate: CLAUDE.md («Tipizzazione completa, mypy strict senza `Any`»), `.claude/rules/tests.md` («I principi di
  codice di CLAUDE.md valgono anche nei test»), `.claude/rules/ci.md`
- Verifica: prova

## Contesto e problema

La regola `NO_ANY` dei test di architettura guarda solo `src/`: `typing.Any` è usato in
`tests/unit/domain/sources/test_price_forecast.py`, `tests/unit/adapters/json/test_cycle_journal.py`, nei test di
`tests/unit/adapters/hyperliquid/` e in `tools/scenario_coverage.py`, `tools/feature_catalog.py`,
`tools/coverage_gate.py`.

## Esito della decisione

- Ogni `Any` di `tests/` e `tools/` si sostituisce col tipo vero: `TypedDict` o dataclass per i documenti JSON letti,
  `object` con restringimento (`isinstance`) per i valori di forma ignota, i tipi della libreria dove esistono.
- La regola `NO_ANY` copre `src/`, `tests/` e `tools/`, con un esempio che la viola e uno conforme per ciascuna.
- mypy strict continua a passare su tutto ciò che controlla oggi.

## Conseguenze

- Nessun cambio di comportamento; solo tipi.

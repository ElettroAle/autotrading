# ADR nomi-degli-adapter-finti-verificati — Nomi degli adapter finti verificati dai test di architettura

- Stato: proposta (28 dicembre 2026)
- Requisiti: Bug 872
- Collegate: CLAUDE.md («Nomenclatura»: `Fake<Ruolo>Adapter`, `InMemory<Ruolo>Adapter`), `.claude/rules/tests.md`
- Verifica: prova

## Contesto e problema

`tests/fakes/cycles.py` definisce `RecordedCycleFailuresAdapter` e `RecordedConsecutiveFailurePausesAdapter`: adapter
finti con un nome fuori dalla nomenclatura, che nessun test verifica.

## Esito della decisione

- I due adapter diventano `FakeCycleFailuresAdapter` e `FakeConsecutiveFailurePausesAdapter` (registrano ciò che
  ricevono, come gli altri `Fake*`), con tutti i loro usi.
- Una regola dei test di architettura: ogni classe di `tests/fakes/` il cui nome finisce in `Adapter` comincia con
  `Fake` o `InMemory`, con un esempio che la viola e uno conforme. Le classi di supporto che non sono adapter
  (`RecordedFill`, `RecordedFlowClosing`, …) restano come sono.

## Conseguenze

- Solo nomi nei test; nessun cambio di produzione.

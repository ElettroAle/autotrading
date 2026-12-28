# ADR eccezioni-delle-vulnerabilita-python-con-scadenza — Vulnerabilità delle dipendenze Python senza correzione accettate con motivo e scadenza

## Stato

proposta

## Requisiti

Bug 810, Task 811; F0.5 (integrazione e rilascio).

## Sostituisce

ADR 0004 nel blocco di ogni vulnerabilità Python senza correzione.

## Contesto

Il job `quality / vulnerabilità` esegue `pip-audit --strict` sulle dipendenze bloccate: qualunque vulnerabilità blocca. Fra l'8 e il 10 dicembre 2026 sono state pubblicate quattro vulnerabilità di orjson (PYSEC-2026-4403, 4404, 4405, 4406) che valgono fino alla 3.13.0, l'ultima versione pubblicata: nessuna correzione esiste. orjson è una dipendenza di `langgraph-checkpoint-postgres`, `langgraph-sdk` e `langsmith`, quindi del ciclo decisionale (ADR 0104), e non si può togliere né sostituire. Il controllo blocca ogni PR.

## Fattori decisionali

- Il proprietario ha già deciso due volte lo stesso caso: una vulnerabilità senza correzione si accetta solo temporaneamente, con motivo e scadenza al più a 14 giorni, e alla scadenza il controllo torna rosso (ADR eccezioni-delle-vulnerabilita-npm-con-scadenza, 17 novembre 2026; ADR eccezioni-delle-vulnerabilita-dell-immagine-con-scadenza, 25 novembre 2026). Qui si applica la stessa regola al terzo controllo; il proprietario non è stato interpellato su questo caso.
- Una vulnerabilità nuova resta sempre bloccante.
- A differenza di picomatch (solo strumenti di sviluppo), orjson è nell'immagine e gira nel worker: il blocco del controllo non toglie la libreria dalle installazioni, che la usano già; impedisce solo ogni altra integrazione.
- `pip-audit` accetta `--ignore-vuln <id>` ma non ha scadenze proprie.

## Decisione

- Le eccezioni stanno in `.pip-audit-ignore` alla radice, con lo stesso formato di `.trivyignore`: per ogni vulnerabilità un commento «# Aggiunta il AAAA-MM-GG.» con il motivo, poi `<id> exp:AAAA-MM-GG` con la scadenza al più 14 giorni dopo.
- L'azione `pip-audit` passa a `pip-audit` un `--ignore-vuln` per ogni voce non scaduta alla data del controllo: una voce scaduta non viene più passata e il controllo torna rosso.
- Prova in `tests/architecture/test_python_vulnerability_exceptions.py`: ogni voce ha il commento datato col motivo e una scadenza entro 14 giorni; l'azione legge il file e scarta le voci scadute.
- Prime voci: le quattro vulnerabilità di orjson, aggiunte l'11 dicembre 2026, scadenza 25 dicembre 2026.

## Alternative scartate

- Attendere la correzione: nessuna PR si integrerebbe, e la libreria resterebbe comunque nelle installazioni.
- `--ignore-vuln` scritto nell'azione senza scadenza: l'eccezione diventerebbe permanente senza una scelta esplicita.
- Togliere LangGraph: è un vincolo architetturale del proprietario (ADR 0104).

## Conseguenze

- Fino alla correzione di orjson le quattro vulnerabilità restano nel worker: due riguardano la scrittura JSON di testi (overflow) e due la lettura. Il worker scrive nei checkpoint anche testi di origine esterna (notizie, risposte del modello).
- Il 25 dicembre 2026 il controllo torna rosso: si aggiorna orjson se la correzione esiste, altrimenti si rinnova con una PR.

## Verifica

Prova `tests/architecture/test_python_vulnerability_exceptions.py`, con esempi che violano e conformi; il controllo «quality / vulnerabilità» della PR.

# ADR importi-ai-centesimi-nella-dashboard — Gli importi in denaro della dashboard si leggono ai centesimi

- Stato: proposta (2 gennaio 2027)
- Requisiti: Bug 919, Task 920
- Collegate: ADR 0018, ADR importi-ai-centesimi-nei-messaggi
- Verifica: prova

## Contesto e problema

La dashboard riscrive gli importi cifra per cifra come li dà l'API, che li tiene esatti. Un valore calcolato porta decine di decimali ed esce dal riquadro, soprattutto sugli schermi stretti. Anche testi lunghi senza spazi possono uscirne.

## Fattori decisionali

- Richiesta del proprietario del 2 gennaio 2027: correggere su tutta la piattaforma.
- ADR importi-ai-centesimi-nei-messaggi: centesimi da un'unità in su, al più quattro cifre significative sotto l'unità.
- ADR 0018: API ed MCP restano con gli importi esatti.
- CLAUDE.md: nessuna duplicazione; codice condiviso della dashboard in `src/utils` e `src/components`.

## Decisione

Una sola funzione condivisa per gli importi in denaro, con la regola dei messaggi, usata in tutte le pagine. Quantità e prezzi degli asset restano con le loro funzioni. Il ritorno a capo dei testi lunghi si mette nei componenti condivisi dei riquadri, non pagina per pagina.

## Alternative scartate

- Arrotondare nell'API: contraddice l'ADR 0018 e toglie precisione a chi la usa.
- Sempre due decimali: un importo piccolo diventerebbe zero.
- Correggere la sola scheda segnalata: il proprietario chiede tutta la piattaforma.

## Conseguenze

- A schermo un importo perde le frazioni di centesimo sopra l'unità; il valore esatto resta nell'API.

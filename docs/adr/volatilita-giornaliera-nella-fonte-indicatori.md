# ADR volatilita-giornaliera-nella-fonte-indicatori — Volatilità a giorni nella fonte indicatori

- Stato: proposta (29 dicembre 2026)
- Requisiti: R5.5.9
- Collegate: ADR parametri-delle-fonti-come-liste-libere, ADR dati-di-regime-nella-fonte-indicatori;
  `.claude/rules/context-sources.md`

## Contesto e problema

Una regola che confronta gli asset per quanto si sono mossi ha bisogno di quel numero nel contesto: farlo calcolare al
modello su decine di asset porta a errori.

## Decisione

Un parametro a lista della fonte indicatori, `volatilita_giorni` (2-3650, vuoto di default), dichiarato accanto a
`tendenza_giorni` e calcolato nel domain sulle stesse candele giornaliere chiuse: deviazione standard campionaria delle
variazioni percentuali delle ultime N chiusure, chiave `tendenza.volatilita_Ng`.

## Alternative scartate

- Volatilità sulle candele orarie: il confronto misurato è sulle chiusure giornaliere.
- Calcolo nel modello dalle serie delle chiusure: errori su molti asset.

## Conseguenze

- Con la lista vuota nessuna chiamata in più e nessun valore nuovo: i flussi esistenti non cambiano.

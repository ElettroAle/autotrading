# ADR serie-di-un-timeframe-disattivabili-nella-fonte-indicatori — Serie di un timeframe disattivabili nella fonte indicatori

## Stato

proposta

## Requisiti

R5.5.8; R1.3.3, R5.1.4, R5.1.6, R5.5.4, R5.5.7.

## Contesto

`ReadIndicatorsUseCase` chiede sempre all'exchange le candele del timeframe breve e del timeframe lungo, perché MACD e volume si calcolano sempre. Hyperliquid ammette 1200 punti di richieste REST al minuto per indirizzo; ogni lettura di candele pesa 20 più 1 ogni 60 candele restituite. Un flusso con 34 asset che usa solo i dati di regime a ore paga comunque due serie per asset e supera il limite: misurato il 10 dicembre 2026, 136 risposte 429 su 136 dopo il superamento.

## Fattori decisionali

- Principio di F5.5 deciso dal proprietario: tutto configurabile, predefinito uguale al comportamento di prima; ogni campo ha la sua descrizione (R5.5.7).
- I parametri delle fonti sono dichiarati nel domain e validati con il loro motivo (ADR parametri-delle-fonti-come-liste-libere); un interruttore ha già la forma di `serie_chiusure`: 0 oppure 1.
- Le letture di mercato di un asset partono in un solo gruppo (ADR letture-di-mercato-di-un-asset-in-parallelo): una serie spenta non entra nel gruppo.
- Gli indicatori estesi si calcolano sulle candele del timeframe lungo (ADR indicatori-estesi-nel-domain).
- Nessuna regola scritta dice quale istante di riferimento ha un dato senza candele del timeframe breve: deciso qui.

## Decisione

- Due parametri, `serie_breve` e `serie_lungo`, `SourceParameter` 0 oppure 1, predefinito 1, con descrizione e motivo del rifiuto («serie_breve vale 0 oppure 1», «serie_lungo vale 0 oppure 1»). Sono definiti nel domain `sources` e dichiarati dall'adapter del mercato per gli indicatori, come `serie_chiusure`: i parametri propri della fonte non tengono interruttori 0/1 (ADR parametri-delle-fonti-come-liste-libere, prova `no_source_keeps_a_flag`).
- Con 0 le candele di quel timeframe non entrano nel gruppo di letture e nessun valore di quel timeframe arriva all'agente: nome del timeframe, serie, ultimi valori, valori mancanti, chiusure di `serie_chiusure` e, per il lungo, gli indicatori estesi anche se scelti.
- Trend su più giorni, dati di regime a ore e valori correnti non cambiano.
- Istante di riferimento del dato: la chiusura dell'ultima candela del timeframe breve se è acceso; altrimenti del lungo; altrimenti delle orarie dei dati di regime; altrimenti delle giornaliere del trend; se non si legge alcuna candela, l'istante della raccolta.
- La scelta vive in un tipo del domain `sources` che legge i due parametri, come `RegimeChoice`; `ReadIndicatorsUseCase` compone il gruppo e i valori da quella scelta.

## Alternative scartate

- Allungare l'attesa della fonte e diluire le richieste: cambia R1.2.5 e un flusso con molti asset aspetterebbe minuti.
- Ricavare le serie dei timeframe più lunghi dalle candele orarie: il peso cresce con le candele restituite e non scende.
- Spegnere da sé una serie quando nessun periodo è scelto: MACD e volume non hanno un parametro, il predefinito cambierebbe ciò che i flussi ricevono.

## Conseguenze

- Un flusso a 34 asset con i soli dati di regime chiede una serie di candele per asset: circa 900 punti invece di 2900.
- I flussi esistenti non cambiano.
- Un secondo adapter di mercato dovrebbe dichiarare i due parametri a sua volta.
- Un utente che spegne il lungo con indicatori estesi scelti non li riceve: lo dice la descrizione del parametro.

## Verifica

Scenari di R5.5.8; prova di architettura che nel gruppo di letture le candele breve e lunga entrano solo se la scelta le accende.

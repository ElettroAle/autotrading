# language: it
@R7.2.7
Funzionalità: R7.2.7 Strategia classica «Bassa volatilità»
  Come utente
  Voglio una strategia classica che vada long sugli asset più calmi e short sui più agitati
  Perché affianchi la forza relativa con un comportamento diverso

  A ogni ciclo, senza modello, gli asset del flusso vanno in classifica per la deviazione standard delle variazioni
  giornaliere degli ultimi giorni (R5.5.9): long sui più calmi, short sui più agitati. Parametri: giorni di volatilità
  (30), calmi (5), agitati (5), fascia di uscita (0), dato minimo (50%), quota (6%), leva (2), stop loss (35%), take
  profit (nessuno). Universo, limiti di rischio ed esecuzione come le altre strategie classiche.

  Contesto:
    Dato che "anna" ha il flusso "beta" con la strategia "Bassa volatilità" e 10 asset con volatilità tutte diverse

  Scenario: Long sui calmi e short sugli agitati
    Quando "beta" esegue un ciclo
    Allora "beta" apre long sui 5 asset più calmi e short sui 5 più agitati
    E il ciclo non chiama alcun modello

  Scenario: Asset che cambia gruppo
    Dato che "beta" ha un long aperto sull'asset più agitato
    Quando "beta" esegue un ciclo
    Allora la decisione sull'asset più agitato è "inverti"

  Scenario: Dati insufficienti
    Dato che la volatilità manca per 6 asset
    Quando "beta" esegue un ciclo
    Allora "beta" non apre posizioni
    E il ciclo registra che il dato è sotto il minimo

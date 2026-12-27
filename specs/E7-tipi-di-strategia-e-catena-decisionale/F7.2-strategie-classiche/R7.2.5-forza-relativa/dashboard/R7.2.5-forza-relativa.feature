# language: it
@R7.2.5
Funzionalità: R7.2.5 Forza relativa
  Come utente
  Voglio una strategia che a ogni ciclo mette in classifica gli asset, va long sui più forti e short sui più deboli
  Perché usi la forza relativa (momentum cross-section), la strategia che ha retto di più sia nella prova storica sia dal vivo, senza costo di modello

  Strategia classica (R7.1.1). A ogni ciclo:
  1. legge per ogni asset del flusso il valore di classifica;
  2. se il valore manca per più asset di quanto ammette il dato minimo, mantiene tutto e lo registra;
  3. ordina gli asset con un valore dal più alto al più basso; a pari valore vale l'ordine alfabetico;
  4. i primi "forti" sono forti; fra gli asset non forti, gli ultimi "deboli" sono deboli; gli altri sono neutri;
  5. decide per ogni asset:
     - forte senza posizione: apri long; forte già long: mantieni; forte in short: inverti;
     - debole senza posizione: apri short; debole già short: mantieni; debole in long: inverti;
     - neutro con una posizione: chiudi, salvo la fascia di uscita; neutro senza posizione: mantieni;
     - asset senza valore: fuori classifica, la sua posizione si mantiene.
  Parametri (predefiniti fra parentesi):
  - Classifica: valore di classifica, un numero delle fonti attive per asset (variazione di prezzo della fonte "indicatori"); periodo della variazione in ore, da 24 a 2160 (336, cioè 14 giorni); forti, da 0 a 20 (5); deboli, da 0 a 20 (5), con 0 per lavorare solo long o solo short; fascia di uscita, da 0 a 20 (0): una posizione long resta finché l'asset è fra i primi "forti + fascia", una short finché è fra gli ultimi "deboli + fascia"; dato minimo, da 10% a 100% (50%).
  - Posizioni: quota del capitale come margine per posizione, da 0,5% a 50% (6%); leva, da 1 alla leva massima del flusso (2); stop loss, da 1% a 90% (25%); take profit, vuoto o da 1% a 500% (vuoto: nessuno).
  Gli ordini seguono l'esecuzione del flusso (a mercato o a limite). Forti più deboli non superano gli asset del flusso.
  Il motivo di ogni decisione dà posto, valore e categoria (per esempio "posto 3 su 34, variazione 336h +12,4%: forte, già long, mantiene").
  Dashboard: pannello a gruppi "Classifica" e "Posizioni" (R7.1.1); nella Panoramica la tabella dell'ultimo ciclo con posto, asset, valore, categoria (forte, debole, neutro, fuori classifica), posizione attuale e azione decisa; su telefono la colonna asset resta fissa e la tabella scorre. Strumenti MCP: stessi parametri; la lettura del ciclo riporta la classifica.

  Contesto:
    Dato che "anna" ha il flusso "beta" con la strategia "Forza relativa", capitale 1000, 2 forti, 2 deboli, quota 6%, leva 2, stop loss 25%, senza take profit
    E che "beta" ha gli asset "A", "B", "C", "D", "E", "F" senza posizioni
    E che le variazioni a 336 ore sono "A" +20%, "B" +10%, "C" +5%, "D" 0%, "E" -5%, "F" -15%

  Scenario: Classifica nella Panoramica
    Dato che "beta" ha eseguito un ciclo
    Quando "anna" apre la Panoramica di "beta"
    Allora la tabella mostra i 6 asset con posto, variazione, categoria, posizione attuale e azione

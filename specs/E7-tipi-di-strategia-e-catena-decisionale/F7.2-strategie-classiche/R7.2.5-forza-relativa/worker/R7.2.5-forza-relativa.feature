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

  Scenario: Forti long e deboli short
    Quando "beta" esegue un ciclo
    Allora "beta" apre long su "A" e "B" e short su "E" e "F", ciascuno con margine 60 e leva 2
    E ogni posizione ha stop loss al 25% dal prezzo di ingresso e nessun take profit
    E "C" e "D" restano senza posizione

  Scenario: Forte già long si mantiene
    Dato che "beta" ha un long aperto su "A"
    Quando "beta" esegue un ciclo
    Allora la decisione su "A" è "mantieni" con il motivo "posto 1 su 6, variazione 336h +20,0%: forte, già long, mantiene"

  Scenario: Forte in short si inverte
    Dato che "beta" ha uno short aperto su "B"
    Quando "beta" esegue un ciclo
    Allora la decisione su "B" è "inverti"

  Scenario: Neutro con posizione si chiude
    Dato che "beta" ha un long aperto su "C"
    Quando "beta" esegue un ciclo
    Allora "beta" chiude il long su "C"

  Scenario: Fascia di uscita
    Dato che "beta" ha fascia di uscita 1 e un long aperto su "C"
    Quando "beta" esegue un ciclo
    Allora la decisione su "C" è "mantieni"

  Scenario: Solo long
    Dato che "beta" ha 0 deboli
    Quando "beta" esegue un ciclo
    Allora "beta" non apre short

  Scenario: Pari valore
    Dato che "B" e "C" hanno entrambi variazione +10%
    Quando "beta" esegue un ciclo
    Allora "B" è al posto 2 e "C" al posto 3

  Scenario: Asset senza valore
    Dato che "beta" ha un long aperto su "D" e la variazione di "D" non è disponibile
    Quando "beta" esegue un ciclo
    Allora "D" è fuori classifica e il long su "D" si mantiene

  Scenario: Dato insufficiente
    Dato che la variazione manca per 4 dei 6 asset
    Quando "beta" esegue un ciclo
    Allora "beta" mantiene tutte le posizioni
    E il ciclo registra "dato disponibile per 2 asset su 6, sotto il minimo del 50%: mantiene"

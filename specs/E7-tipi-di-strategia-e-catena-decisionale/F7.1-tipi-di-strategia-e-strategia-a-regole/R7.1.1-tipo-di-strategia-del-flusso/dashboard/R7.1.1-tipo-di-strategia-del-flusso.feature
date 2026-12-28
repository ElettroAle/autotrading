# language: it
@R7.1.1
Funzionalità: R7.1.1 Tipo di strategia del flusso
  Come utente
  Voglio scegliere come decide un flusso: con l'IA, con una strategia classica o con regole mie
  Perché paghi un modello solo dove serve e possa usare strategie note senza scriverle

  Tipi:
  - Discrezionale: l'agente IA di oggi (F1.4), con fornitore, chiave, modello, memoria, istruzioni, system prompt e confidenza minima;
  - Classica: una strategia del catalogo (F7.2) con i suoi parametri;
  - A regole: le regole dell'utente (R7.1.2).
  I flussi esistenti sono discrezionali e restano invariati. Una creazione che non indica il tipo crea un flusso discrezionale.
  Creazione nella dashboard. In cima al form c'è la sezione "Come decide", con schede raggruppate e nessuna preselezionata:
  - "Con l'IA": Discrezionale;
  - "Strategie classiche": una scheda per ogni strategia del catalogo, con nome, una frase su cosa fa ed etichette (per esempio "più asset", "long e short", "fonte: indicatori");
  - "Regole tue": A regole.
  Il resto del form compare dopo la scelta. Su telefono le schede sono una sotto l'altra.
  Scelta una strategia classica compaiono la lista delle sue configurazioni predefinite (R7.2.6) e il pannello dei suoi parametri: parametri a gruppi, pulsante info su ognuno, valore predefinito, valori ammessi ed errore sotto il campo; in cima al pannello una frase in italiano che riassume la strategia e si aggiorna a ogni modifica (per esempio "Ogni 24 ore mette in classifica i 34 asset per variazione a 336 ore, va long sui 5 più forti e short sui 5 più deboli, 6% del capitale per posizione con leva 2").
  Scelto A regole compare l'editor delle regole (R7.1.3).
  Campi per tipo:
  - solo Discrezionale: fornitore, chiave, modello, memoria, istruzioni, system prompt, confidenza minima e contesti per l'agente;
  - tutti i tipi: nome, conto, capitale, asset (lista o universo automatico, R7.2.4), ciclo (intervallo e orario fisso, R1.1.9), rischio, esecuzione, commissioni ed esposizione del conto.
  Fonti: per Classica sono quelle che servono alla strategia, in sola lettura con i loro parametri e la dicitura "attivata dalla strategia"; per A regole e Discrezionale si scelgono come oggi.
  Avviso di coerenza: se i limiti di rischio del flusso taglierebbero gli ordini che la strategia può dare, il form lo dice prima del salvataggio, con il calcolo (per esempio "10 posizioni da 6% di margine fanno 60%, il massimo complessivo è 50%: le ultime aperture verrebbero ridotte"). L'avviso non impedisce il salvataggio.
  Modifica: le impostazioni del flusso sono lo stesso form, già compilato. Cambiare tipo o strategia chiede una conferma che elenca le posizioni aperte: dal ciclo successivo le gestisce la strategia nuova, che può chiuderle; take profit e stop loss restano quelli fissati all'apertura. Ogni modifica è una versione nuova della configurazione (R1.1.3); l'elenco delle versioni mostra tipo, strategia e configurazione di partenza e, fra due versioni, le differenze dei parametri (per esempio "forti 5 → 4").
  Pagina del flusso:
  - intestazione: etichetta col tipo e, per Classica, strategia e configurazione di partenza (per esempio "Classica · Forza relativa · 14 giorni, 34 asset, 5 contro 5"), con "modificata" se i valori ne differiscono;
  - Panoramica: scheda "Strategia" con la frase riassuntiva e i parametri principali;
  - Cicli: per Classica e A regole, al posto del ragionamento del modello, "Decisione della strategia" con, per ogni asset, i valori letti e il motivo; nessuna riga di costo del modello;
  - Decisioni: per Classica e A regole il motivo è quello della strategia e la confidenza è "—".
  Elenco e classifica dei flussi: etichetta del tipo; dove oggi c'è il modello compare il nome della strategia per Classica e "Regole" per A regole; filtro per tipo.
  Duplicazione, esportazione e importazione della configurazione portano tipo, strategia, parametri, configurazione di partenza e regole.
  Strumenti MCP: creazione e modifica di un flusso accettano tipo e, per Classica, strategia e parametri; lettura del flusso, elenco e classifica dei flussi riportano tipo, strategia e configurazione di partenza; lettura di un ciclo riporta la decisione della strategia con valori e motivi. Stesse regole e stessi errori della dashboard.
  Fuori ambito: catena di più blocchi (F7.4).

  Contesto:
    Dato che "anna" ha il conto simulato "sim" con 10000 di saldo

  Scenario: I flussi esistenti sono discrezionali
    Dato che "anna" ha il flusso "alfa" creato prima di questo requisito
    Quando "anna" apre la pagina di "alfa"
    Allora "alfa" ha l'etichetta "Discrezionale"
    E "alfa" decide con l'agente come oggi

  Scenario: La scelta del tipo apre il resto del form
    Quando "anna" apre la creazione di un flusso nella dashboard
    Allora il form mostra solo la sezione "Come decide" con i gruppi "Con l'IA", "Strategie classiche" e "Regole tue"
    E nessuna scheda è selezionata

  Scenario: Strategia classica senza campi dell'IA
    Quando "anna" sceglie nella creazione la scheda "Forza relativa"
    Allora il form mostra la lista delle configurazioni predefinite e il pannello dei parametri della strategia
    E il form non mostra fornitore, chiave, modello, memoria, istruzioni, system prompt, confidenza minima e contesti per l'agente
    E la fonte "indicatori" compare in sola lettura con la dicitura "attivata dalla strategia"

  Scenario: Frase riassuntiva aggiornata dal vivo
    Dato che "anna" ha scelto nella creazione la strategia "Forza relativa" con i valori predefiniti
    Quando "anna" porta i forti da 5 a 4
    Allora la frase in cima al pannello dice "va long sui 4 più forti"

  Scenario: Parametro fuori dai valori ammessi
    Dato che "anna" ha scelto nella creazione la strategia "Forza relativa"
    Quando "anna" scrive 25 nei forti e salva
    Allora sotto il campo compare "da 0 a 20"
    E il flusso non è creato

  Scenario: Avviso di coerenza col rischio
    Dato che "anna" ha scelto la strategia "Forza relativa" con 5 forti, 5 deboli e quota 6%
    E che il rischio del flusso ha esposizione complessiva massima 50%
    Quando "anna" salva il flusso
    Allora il form avvisa "10 posizioni da 6% di margine fanno 60%, il massimo complessivo è 50%: le ultime aperture verrebbero ridotte"
    E il flusso è creato

  Scenario: Cambio di strategia con posizioni aperte
    Dato che "anna" ha il flusso discrezionale "beta" con un long aperto su "BTC" con stop loss a 97
    Quando "anna" sceglie per "beta" la strategia "Forza relativa"
    Allora la conferma elenca il long su "BTC"
    Quando "anna" conferma
    Allora "beta" ha una versione nuova della configurazione con tipo "Classica"
    E il long su "BTC" tiene lo stop loss a 97
    E dal ciclo successivo "beta" decide con la strategia "Forza relativa"

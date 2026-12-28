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

  Scenario: Creazione senza tipo
    Quando "anna" crea con gli strumenti MCP il flusso "gamma" senza indicare il tipo
    Allora "gamma" è un flusso discrezionale

  Scenario: Stesse regole dagli strumenti MCP
    Quando "anna" crea con gli strumenti MCP il flusso "delta" di tipo "Classica" con la strategia "Forza relativa" e 25 forti
    Allora la creazione è rifiutata con lo stesso motivo della dashboard

  Scenario: Lettura del tipo dagli strumenti MCP
    Dato che il flusso "beta" ha la strategia "Forza relativa" partita dalla configurazione "14 giorni, 34 asset, 5 contro 5"
    Quando "anna" legge "beta" con gli strumenti MCP
    Allora la risposta riporta tipo "Classica", strategia "Forza relativa", i parametri e la configurazione di partenza

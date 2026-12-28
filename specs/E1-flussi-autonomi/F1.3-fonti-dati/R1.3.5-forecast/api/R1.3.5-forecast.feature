# language: it
@R1.3.5
Funzionalità: R1.3.5 Fonte forecast
  Come utente
  Voglio che l'agente riceva una previsione del prezzo di ogni asset agli orizzonti scelti, 15 minuti e 1 ora se non
  li scelgo
  Perché tenga conto della direzione attesa del prezzo nel breve

  Per ogni asset e orizzonte la previsione riporta: ultimo prezzo, prezzo previsto, variazione percentuale
  prevista, orizzonte. Gli orizzonti sono una lista del flusso, predefinita 15 minuti e 1 ora (R5.1.6).
  La previsione la calcola il servizio di previsione (Prophet) sullo storico dei prezzi dell'exchange; la profondità
  dello storico per gli orizzonti più brevi di un giorno è un parametro del flusso, in giorni da 1 a 90, predefinito 7.
  Ogni previsione si registra; allo scadere dell'orizzonte si registra accanto il prezzo effettivo, per la
  valutazione dell'errore (R3.6.1).
  Se lo storico disponibile è più corto della profondità richiesta, la previsione usa lo storico disponibile e il
  contesto lo dichiara.

  Fuori ambito: orizzonti di almeno un giorno (R5.1.5), la valutazione dell'errore delle previsioni (R3.6.1).

  Contesto:
    Dato che "anna" ha il flusso "alfa" con asset "BTC" e la fonte "forecast" attiva

  Schema dello scenario: Profondità dello storico fuori dall'intervallo
    Quando "anna" imposta sul flusso "alfa" la fonte "forecast" con profondità storico giorni <valore>
    Allora la modifica è rifiutata con il motivo "parametro fuori dai valori ammessi: profondità storico giorni, da 1 a 90"

    Esempi:
      | valore |
      | 0      |
      | 91     |

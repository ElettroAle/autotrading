# language: it
@R6.4.2
Funzionalità: R6.4.2 Riepilogo dei risultati dei flussi
  Come utente
  Voglio vedere subito come sta andando ogni flusso
  Perché capisco in un colpo d'occhio guadagno, esposizione ed errori senza leggere tabelle

  In cima alla pagina del flusso e in ogni scheda dell'elenco dei flussi un riepilogo mostra: guadagno attuale e
  guadagno nel periodo scelto, ciascuno come importo nella valuta di regolamento del conto e come percentuale sul
  capitale iniziale, verde se positivo e rosso se negativo; numero di posizioni aperte, che porta alle posizioni
  aperte del flusso; numero di cicli falliti nel periodo, evidenziato solo se maggiore di zero, che porta ai cicli del
  flusso filtrati sui falliti. Il guadagno nel periodo va dalla prima equity registrata dai cicli nel periodo al
  valore alla fine del periodo: il valore attuale del flusso se il periodo arriva a ora, l'ultima equity registrata se
  finisce prima. Con il periodo «Dall'inizio» coincide con il guadagno attuale e il riepilogo mostra solo il guadagno
  attuale. Nell'elenco il periodo è quello scelto in cima all'elenco (R2.2.8). La fila degli esiti dei cicli recenti
  nelle schede dell'elenco è tolta: il riepilogo la sostituisce. Le schede dell'elenco mostrano in secondo piano
  conto, modello, versione, ultima e prossima esecuzione; la voce Ambiente è tolta perché l'installazione è già
  indicata in alto.

  Scenario: Il periodo che arriva a ora si chiude sul valore attuale
    Dato che il flusso "alfa" valeva 1000 USDC al suo ultimo ciclo, ieri
    E che il flusso "alfa" vale ora 960 USDC
    Quando "anna" sceglie il periodo "7 giorni"
    Allora guadagno nel periodo, rendimento delle statistiche e rendimento della classifica arrivano a 960 USDC

  Scenario: Un solo ciclo nelle ultime 24 ore
    Dato che il flusso "alfa" valeva 1000 USDC al suo unico ciclo delle ultime 24 ore
    E che il flusso "alfa" vale ora 970 USDC
    Quando "anna" sceglie il periodo "24 ore"
    Allora il guadagno nel periodo è -30 USDC

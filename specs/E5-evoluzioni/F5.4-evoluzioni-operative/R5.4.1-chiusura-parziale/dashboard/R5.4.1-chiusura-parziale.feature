# language: it
@R5.4.1
Funzionalità: R5.4.1 Chiusura parziale
  Come utente
  Voglio che una posizione si possa chiudere in parte
  Perché si incassa una parte del guadagno lasciando correre il resto

  Nella decisione di chiusura l'agente può indicare la percentuale della posizione da chiudere, da 1 a 100
  (100, o nessuna percentuale, è la chiusura totale di oggi). Anche il comando manuale di chiusura accetta una
  percentuale. Una chiusura parziale sotto l'importo minimo dell'exchange non si esegue, come ogni ordine sotto
  il minimo; una che lascerebbe un residuo sotto il minimo chiude tutto. Il PnL della parte chiusa è realizzato e
  la posizione restante conserva prezzo di apertura, stop loss e take profit, con quantità ridotta (RF-17.08).

  Impostazione del flusso: chiusura parziale, opzione spenta per impostazione predefinita e per i flussi esistenti.
  Con l'opzione spenta l'agente non può chiudere in parte; il comando manuale accetta sempre la percentuale.
  L'opzione si imposta nel modulo del flusso della dashboard, dall'API e dagli strumenti MCP, come «porta al minimo».

  Scenario: Opzione nel modulo del flusso
    Quando "anna" attiva "Chiusura parziale" nel modulo del flusso "beta" e salva
    Allora "beta" ha la chiusura parziale attiva

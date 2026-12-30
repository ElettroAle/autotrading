# ADR valore-dei-flussi-registrato-dal-controllo-dei-conti — Il controllo dei conti registra il valore dei flussi

- Stato: proposta (29 dicembre 2026)
- Requisiti: R2.2.8 (897), Task 898
- Collegate: ADR 0120, ADR riconciliazione-periodica-dei-conti-con-posizioni-aperte, ADR periodo-chiuso-sul-valore-attuale-del-flusso (resta valida: nessun job nuovo, nessuna lettura in più)
- Verifica: prova

## Contesto e problema

La curva ha un punto per ciclo; con un ciclo al giorno è una spezzata grossolana. Il proprietario la vuole più fitta solo se non pesa sulle prestazioni. La piattaforma deve poter avere altri broker.

## Fattori decisionali

- Richiesta del proprietario del 29 dicembre 2026 e criteri di accettazione del requisito.
- CLAUDE.md: regola delle dipendenze e delle porte, parte MCP di ogni lettura dei dati dell'utente, nessuna logica di business nella dashboard.

## Opzioni considerate

1. Registrare il valore dalla lettura che il controllo periodico dei conti fa già.
2. Un job nuovo di campionamento: letture in più al broker; escluso da ADR periodo-chiuso-sul-valore-attuale-del-flusso.
3. Ricostruire la curva dalle candele alla visualizzazione: troppe richieste e legata ai limiti del broker.

## Esito della decisione

Opzione 1. L'esito della riconciliazione porta l'`AccountActivity` già letta attraverso `AccountActivityPort`; il controllo periodico (`ReconcileOpenAccountsUseCase`) ne ricava il valore di ogni flusso del conto che lo occupa, con la stessa regola del domain dello stato attribuito, e lo registra attraverso una porta propria del contesto `flows`. Nessuna chiamata in più alla porta del broker e nulla di specifico di un broker: ogni adapter che realizza le porte di oggi basta. I valori stanno in una tabella separata da `equity_snapshots`, con RLS per tenant e partizioni per mese, così statistiche, classifica, limiti di perdita e notifiche non cambiano. Un errore nella registrazione non interrompe la riconciliazione né i cicli.

### Conseguenze

- Con dieci flussi e un controllo ogni 5 minuti, al più circa 2.900 righe al giorno. I conti senza posizioni aperte non sono letti e non hanno punti in più: il loro valore non cambia. Vale dal rilascio in poi.

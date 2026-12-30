# ADR curva-dell-equity-dettagliata-con-i-cicli-marcati — La curva dettagliata unisce cicli e letture, entro 1000 punti

- Stato: proposta (29 dicembre 2026)
- Requisiti: R2.2.8 (897), Task 899
- Sostituisce: nell'ADR periodo-chiuso-sul-valore-attuale-del-flusso, «La curva dell'equity disegnata nei grafici (R2.2.3) resta sui soli cicli»
- Collegate: ADR 0137, ADR valore-dei-flussi-registrato-dal-controllo-dei-conti
- Verifica: prova

## Contesto e problema

La curva del flusso deve mostrare i valori registrati fra i cicli senza cambiare il confronto e senza appesantire la pagina. La regola del progetto vuole la parte MCP, con gli stessi casi d'uso.

## Fattori decisionali

- Richiesta del proprietario del 29 dicembre 2026 e criteri di accettazione del requisito.
- CLAUDE.md: regola delle dipendenze e delle porte, parte MCP di ogni lettura dei dati dell'utente, nessuna logica di business nella dashboard.

## Opzioni considerate

1. Lo stesso caso d'uso, con la curva dettagliata a richiesta; riduzione dei punti nel domain.
2. Servire sempre la curva dettagliata: cambierebbe il confronto fra flussi.
3. Ridurre i punti nel browser: porta comunque tutti i dati e mette logica nella dashboard.

## Esito della decisione

Opzione 1. Ogni punto dice se è di un ciclo. Senza richiesta di dettaglio la risposta di `GET /flows/{flow_id}/equity` ha i soli cicli, come oggi. Con il dettaglio comprende i valori fra i cicli, ridotti in modo uniforme nel tempo perché i punti totali siano al più 1000; i punti dei cicli restano tutti e, se da soli arrivano a 1000, la curva ha solo quelli. Un nuovo strumento MCP `read_flow_equity`, con l'accesso Entra dell'utente, restituisce la curva dettagliata con lo stesso caso d'uso.

### Conseguenze

- La riduzione è un calcolo puro, con unit test sui limiti.

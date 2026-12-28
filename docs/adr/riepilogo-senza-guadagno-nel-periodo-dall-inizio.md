# ADR riepilogo-senza-guadagno-nel-periodo-dall-inizio — Con il periodo «Dall'inizio» il riepilogo mostra solo il guadagno attuale

- Stato: proposta (23 dicembre 2026)
- Requisiti: Bug 849, Task 851; R6.4.2, R6.4.7
- Sostituisce: nell'ADR riepilogo-dei-risultati-nella-dashboard, la voce «Guadagno nel periodo» mostrata con ogni
  periodo
- Collegate: ADR periodo-chiuso-sul-valore-attuale-del-flusso, ADR nomi-e-istanti-dei-guadagni, ADR
  riepilogo-dei-risultati-nella-dashboard
- Verifica: prova

## Contesto e problema

Con l'ADR periodo-chiuso-sul-valore-attuale-del-flusso, con il periodo «Dall'inizio» il guadagno nel periodo coincide
con il guadagno attuale: il riepilogo (pagina del flusso e schede dell'elenco) mostrerebbe due volte lo stesso numero.

## Fattori decisionali

- Decisione del proprietario (23 dicembre 2026, in chat): con «Dall'inizio» il guadagno nel periodo non si mostra.
- La dashboard non ha logica di business che l'API non esponga (ADR 0116): decide solo che cosa mostrare, dal periodo
  scelto che già conosce.

## Opzioni considerate

1. La dashboard non mostra la voce «Guadagno nel periodo» quando il periodo scelto è «Dall'inizio».
2. L'API non restituisce il guadagno nel periodo con «Dall'inizio».

## Esito della decisione

Scelta l'opzione 1: una scelta di presentazione, l'API resta uguale per ogni periodo (interfaccia programmatica e MCP
compresi). Nel riepilogo della pagina del flusso e delle schede dell'elenco, con il periodo «Dall'inizio» la voce
«Guadagno nel periodo» non compare; con ogni altro periodo compare come oggi.

### Conseguenze

- Il riepilogo con «Dall'inizio» ha una voce in meno; la griglia si riempie con le voci che restano.

## Alternative scartate

- Togliere il dato dall'API (opzione 2): cambierebbe il contratto dell'interfaccia programmatica per una scelta di
  presentazione.

## Prove

- Unit test del componente del riepilogo con «Dall'inizio» e con un altro periodo; scenario della dashboard in R6.4.2.

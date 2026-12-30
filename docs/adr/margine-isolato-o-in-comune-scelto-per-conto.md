# ADR margine-isolato-o-in-comune-scelto-per-conto — Il margine è una scelta del conto, isolato se non scelto

- Stato: proposta (30 dicembre 2026)
- Requisiti: R6.3.6 (889); R0.3.1
- Supera: la parte dell'ADR 0095 per cui ogni posizione della piattaforma ha sempre margine isolato
- Verifica: scenari e prove unitarie

## Contesto e problema

Con il margine isolato una posizione che va male viene liquidata da sola anche quando il resto del conto guadagna. Lo
studio stima che le strategie che chiudono e invertono da sé rendano di più con il margine in comune. Il proprietario
lo vuole sui conti simulati e su quelli veri, spento di partenza.

## Fattori decisionali

- Risposta del proprietario del 30 dicembre 2026: conti di prova e veri; chi non lo attiva resta isolato.
- ADR 0095: l'isolamento protegge i flussi che condividono un conto (RF-03.03). Resta il predefinito.
- Hyperliquid fissa il modo di margine con la leva, per asset, e non lo cambia con una posizione aperta.

## Opzioni considerate

1. Scelta del conto.
2. Scelta del flusso.
3. In comune solo sul simulato.

## Decisione

Opzione 1. Il conto porta il modo di margine (`MarginMode`), predefinito isolato, persistito con migrazione che lascia
isolati i conti esistenti. Il modo di ogni apertura lo decide il domain dal conto e dal mercato: un asset che
l'exchange ammette solo isolato resta isolato. I casi d'uso lo passano a `ExchangePort.set_leverage`, già prevista
dall'ADR 0095. Si cambia con un caso d'uso proprio, rifiutato se il conto ha posizioni aperte o ordini in attesa, ed
esposto da API, server MCP e dashboard. Il margine dichiarato dall'exchange resta quello mostrato (ADR 0067).

## Alternative scartate

- Scelta del flusso: il margine in comune riguarda il saldo del conto, quindi anche gli altri flussi.
- Solo simulato: i risultati di prova non varrebbero con i soldi veri.

## Conseguenze

Su un conto con margine in comune la perdita di un flusso può consumare il capitale di un altro (deroga a RF-03.03,
scelta dall'utente) e una posizione può perdere più del suo margine.

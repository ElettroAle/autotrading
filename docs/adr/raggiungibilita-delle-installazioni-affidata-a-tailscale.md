# ADR raggiungibilita-delle-installazioni-affidata-a-tailscale — Raggiungibilità delle installazioni affidata a Tailscale

- Stato: proposta (28 dicembre 2026)
- Requisiti: nessuno; decisione del proprietario del 28 dicembre 2026, che toglie R6.6.5 e le frasi di rete di R0.5.4,
  R6.6.1 e R6.6.6
- Sostituisce: in ADR installazioni-raggiungibili-da-internet-con-tailscale-funnel, la prova «Gli scenari `@pipeline` di
  R6.6.5 si provano con la run del rilascio in dev» e il requisito R6.6.5 come motivo della decisione; il resto resta
  valido
- Collegate: ADR 0013, ADR installazioni-raggiungibili-da-internet-con-tailscale-funnel, ADR nessun-test-escluso-o-saltato

## Contesto

Da quali reti si raggiungono dashboard, API, server MCP e macchina di un'installazione, con quale nome e certificato
HTTPS e come la si amministra è una scelta di infrastruttura: è già cambiata due volte (solo tailnet, ADR 0013; HTTPS
pubblico con Funnel, ADR installazioni-raggiungibili-da-internet-con-tailscale-funnel) e può cambiare ancora. Scritta
in un requisito (R6.6.5, le frasi di rete di R0.5.4) diventava un comportamento fisso da rispettare, e i suoi scenari
`@pipeline` provavano in realtà Tailscale: la rete privata, Funnel, il certificato del nome `.ts.net`, Tailscale SSH.
Nessuna prova del repository può verificare un servizio esterno come quello, e quegli scenari non avevano passi.

## Decisione

- La raggiungibilità delle installazioni è affidata a Tailscale: rete privata dell'installazione, nome e certificato
  HTTPS, pubblicazione su internet con Funnel, accesso amministrativo con Tailscale SSH e policy del tailnet. La scelta
  in vigore è quella delle ADR dell'installazione (oggi ADR 0013 per quanto non sostituito e ADR
  installazioni-raggiungibili-da-internet-con-tailscale-funnel), non un requisito.
- Nessuno scenario Gherkin e nessun controllo dal vivo verifica la rete: nessun requisito la descrive, quindi non c'è
  nulla da saltare (ADR nessun-test-escluso-o-saltato resta intera).
- Si prova solo ciò che il repository scrive: i test di architettura sui file di deploy (che cosa si pubblica con
  Funnel, su quale porta, l'attributo `funnel` nella policy del tailnet) restano come sono.
- Un cambio della raggiungibilità si decide con una nuova ADR che sostituisce questa parte delle precedenti e cambia
  `deploy/`.

## Alternative scartate

- Marcare gli scenari di Tailscale come saltati: contraddice ADR nessun-test-escluso-o-saltato e lascia nei requisiti
  un comportamento che può cambiare.
- Controllo dopo il rilascio da una macchina fuori dalla rete privata (richieste senza token che si aspettano 401, SSH
  pubblico rifiutato): prova Tailscale, non il codice del repository, e lega il rilascio a un servizio esterno.

## Conseguenze

- R6.6.5 è rimossa dalla board e i suoi `.feature` sono tolti; R0.5.4 chiede solo una macchina per installazione;
  R6.6.1 e R6.6.6 non nominano più internet; lo scenario «Collegamento a dev» di R6.6.6 è tolto.
- Un malfunzionamento di Tailscale (Funnel spento, certificato non rinnovato) non lo segnala la pipeline: lo si vede
  usando l'installazione.

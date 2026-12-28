# ADR test-di-integrazione-degli-adapter-di-sistemi-esterni — Test di integrazione dei sette adapter di sistemi esterni

- Stato: proposta (28 dicembre 2026)
- Requisiti: Bug 873
- Collegate: CLAUDE.md («Test»), `.claude/rules/tests.md` («Integrazione»), ADR nessun-test-escluso-o-saltato, ADR
  fonti-provate-su-risposte-registrate, ADR 0015 (PostgreSQL di test nella pipeline)
- Verifica: prova

## Contesto e problema

CLAUDE.md vuole un test di integrazione contro la tecnologia vera per ogni adapter che parla con un sistema esterno.
Ne mancano sette: `telegram`, `smtp`, `oidc`, `worker`, `libsodium`, `apscheduler`, `grafana_cloud`. Hanno solo unit
test con il sistema simulato. Per alcuni la pipeline non ha credenziali vere (bot Telegram, Grafana Cloud): come per i
fornitori IA, si prova il sistema vero con una credenziale inventata, che ne riceve il rifiuto reale.

## Fattori decisionali

- `.claude/rules/tests.md`: i test `integration` girano solo nella pipeline, a ogni PR; nessun test saltato.
- I fornitori IA si provano già dal vivo con una chiave inventata (`tests/integration/providers/`).
- Nessun segreto nuovo nella pipeline; nessun ordine o messaggio vero verso persone.
- La pipeline ha già i service container (PostgreSQL) e l'immagine candidata.

## Esito della decisione

Un file `tests/integration/<tecnologia>/test_<adapter>.py` per cartella, marker `integration`:

- `libsodium`: chiavi vere generate nel test; ciò che i sealer sigillano lo aprono gli opener, per credenziali dei conti,
  chiavi dei fornitori, segreti delle fonti e password di posta; un tenant diverso o una chiave diversa non apre.
- `apscheduler`: lo scheduler vero esegue un ciclo pianificato e un controllo periodico e giornaliero su intervalli
  brevi, e si ferma pulito.
- `worker`: l'API interna vera del worker, servita da `create_worker_application` su uvicorn in locale con il
  PostgreSQL di test della pipeline; gli adapter `Worker*` la chiamano via HTTP: con il token giusto rispondono, con un
  token sbagliato ricevono il rifiuto tradotto nell'errore della porta. Basta una lettura per gruppo di adapter che non
  manda ordini né messaggi.
- `oidc`: discovery e chiavi pubbliche lette dal vivo da Entra per un tenant pubblico; un token firmato con una chiave
  locale è rifiutato dal verificatore vero.
- `telegram`: il Bot API vero con un token inventato risponde 401, tradotto nell'errore tipizzato della porta. La causa
  non si conserva perché contiene il token (`tech-telegram.md`), quindi l'errore resta quello della consegna
  ritentata di R1.8.2: il test non ne verifica la permanenza.
- `grafana_cloud`: l'endpoint OTLP vero con credenziali inventate rifiuta l'invio; l'adapter lo tratta come la sua
  regola dice (la telemetria non ferma il servizio).
- `smtp`: un server SMTP vero come service container della pipeline (immagine fissata per digest, come PostgreSQL);
  il mailer invia e il messaggio si legge dall'API del server di prova; credenziali sbagliate danno l'errore tipizzato.
- Una regola dei test di architettura: ogni cartella di `adapters/outbound/` fuori dall'elenco degli adapter che lavorano
  solo nel processo (`json`, `threads`, `process_memory`, `system_clock`, `dashboard`) ha almeno un test `integration`.

## Conseguenze

- Il job `test` della pipeline ha un service container in più (SMTP); `.claude/rules/ci.md` lo nomina.
- I test dal vivo verso Entra, Telegram e Grafana dipendono dalla loro raggiungibilità, come oggi i fornitori IA.

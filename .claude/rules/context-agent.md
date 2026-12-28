---
paths:
  - "src/autotrading/*/agent/**"
  - "tests/**/agent/**"
  - "specs/E1-flussi-autonomi/F1.4-agente-ia/**"
---

# Contesto agent

L'agente IA: chiavi dei fornitori, modelli, contesto, decisione e costo.

## Glossario

- **Provider key**: chiave dell'utente presso un fornitore di modelli, al massimo una per fornitore, senza verifica
  presso il fornitore (R1.4.1, ADR 0108). È una mappa sui campi che il catalogo dichiara per quel fornitore
  (`api_key` se non ne dichiara altri, R2.3.9, ADR 0159).
- **Model catalog**: modelli disponibili con fornitore, nome, parametri ammessi, valori predefiniti e
  prezzi (R1.4.2).
- **Agent context**: system prompt del flusso già reso (istruzioni, regole operative e formato nel predefinito, R1.4.8),
  ora, stato del flusso (mai il saldo del conto), dati delle fonti con i pesi, dati mancanti (R1.4.3); con le opzioni
  del flusso anche memoria delle decisioni precedenti (R5.3.4, R5.3.5), aperture bloccate dopo perdite consecutive
  (R5.5.2), esposizione degli altri flussi del conto (R5.5.5, ADR
  esposizione-degli-altri-flussi-nel-contesto-dell-agente) e costo di andata e ritorno di una posizione (R5.5.6). Un
  flusso classico non ha contesto per il modello (R7.1.1). `AgentContext` non ha testo di sistema cablato: lo scrive
  `flows`; `agent` dichiara solo le azioni ammesse (`ListAgentActionsUseCase`) che il prompt nomina.
- **Decision**: per ogni asset del flusso un'azione fra `apri` (long o short, quota dei soldi del flusso da 0 a 1,
  leva, piano di uscita con stop e obiettivo), `chiudi` (totale; con la chiusura parziale attiva nel flusso, la
  percentuale da 1 a 100, R5.4.1), `mantieni`, `aggiorna` (il piano di uscita di una posizione aperta, R3.1.3) e
  `inverti` (chiusura e apertura opposta, R1.4.10), con il ragionamento e la confidenza da 0 a 100 (R1.4.4, R3.1.4).
- **Non-conforming decision**: campo mancante, valore fuori tipo o intervallo, azione non ammessa, asset
  non del flusso; si scarta con il motivo. Un asset senza decisione vale `mantieni`, registrato come mancante
  (R1.4.5).
- **Call cost**: token in ingresso e in uscita e costo in USD per chiamata; dal fornitore, altrimenti dal
  catalogo, altrimenti non disponibile (R1.4.6).

## Regole

- Le chiavi dei fornitori si conservano come le credenziali dei conti (ADR 0007): cifrate con la chiave
  pubblica, decifrabili solo dal `worker`, mai in una risposta, in un log o nel contesto.
- Un flusso usa solo modelli di fornitori di cui l'utente ha la chiave.
- Nessun limite di spesa sulla piattaforma: per il modello il flusso va in pausa quando il fornitore dichiara il
  credito esaurito o la chiave non valida (errore permanente, ciclo decisionale di `flows`) o quando la chiave è
  scaduta (ADR controllo-giornaliero-delle-scadenze); le altre pause automatiche (cicli falliti consecutivi, R3.2.4)
  sono di `flows`.
- Un errore temporaneo del fornitore si ritenta nella stessa decisione, fino a 3 nuovi tentativi dopo 2, 8 e 30
  secondi, col costo e il numero dei tentativi registrati nel ciclo (R1.4.9, ADR ritentativo-del-modello-nel-ciclo,
  ADR tentativi-del-modello-registrati-nel-ciclo). Una risposta arrivata ma non leggibile per intero scarta tutte le
  decisioni e non si ritenta (R1.4.5).
- Le posizioni aperte nel contesto portano prezzo di mercato e PnL non realizzato dell'exchange del conto e le regole
  operative dicono di valutarle solo con quelli: le fonti possono leggere un'altra rete o piazza (R1.4.7, ADR
  prezzo-di-mercato-dichiarato-dall-exchange).
- Formato della risposta, lettura delle decisioni, contesto e costo sono regole del domain (`AgentResponse`,
  `AgentContext`, `ModelUsage`, ADR risposta-contesto-e-costo-dell-agente-con-chiusura-in-percentuale): le chiavi
  della risposta sono i nomi dei campi dei motivi di scarto.
- Il modello riceve il formato delle decisioni come vincolo (`DECISIONS_FORMAT`, schema JSON rigido costruito dalle
  chiavi di `AgentResponse`): `AskAgentUseCase` lo passa a `ModelCallPort.call` e l'adapter lo fa imporre al fornitore
  dove il modello lo supporta. La lettura di `AgentResponse` resta il controllo finale (ADR
  risposta-del-modello-con-schema-rigido).
- La chiamata al modello passa dalla libreria LiteLLM nel solo `worker` (`adapters/outbound/litellm`, ADR 0148) o
  dall'API di OpenRouter (ADR 0109): la chiave dell'utente viaggia nella sola chiamata del suo flusso, nessuna
  chiave dei fornitori della piattaforma. 401/403 chiave non valida e 402 credito
  esaurito sono permanenti, ogni altro errore è transitorio con il messaggio originale.

- La chiave non si verifica presso il fornitore alla registrazione né alla sostituzione: una chiave non valida
  emerge al primo ciclo come `ModelKeyRejectedError`, permanente (R1.2.4, ADR 0108).
- Il catalogo LiteLLM viene dalla mappa dei modelli della libreria (ADR 0148): i modelli di chat dei fornitori
  abilitati nell'adapter, con parametri e prezzi della mappa; l'`api` lo chiede al `worker` (ADR 0149). Abilitare
  un fornitore è solo un nome nelle impostazioni dell'adapter; nessun catalogo scritto a mano. I casi d'uso che
  leggono solo i modelli ricevono i cataloghi (`ModelCatalogs`), non le fabbriche.

## Porte del contesto

Repository delle chiavi, cifratura e decifratura delle chiavi, catalogo dei modelli, chiamata al modello con
risposta strutturata e costo, attesa tra i tentativi (`PausePort`).

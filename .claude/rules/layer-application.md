---
paths:
  - "src/autotrading/application/**"
  - "tests/unit/application/**"
---

# Livello application

Contiene i casi d'uso (cosa sa fare il sistema) e le porte (cosa serve al sistema dal mondo esterno).

## Casi d'uso

- Un caso d'uso per modulo: `application/<contesto>/<verbo>_<oggetto>.py`.
- Classe `<Verbo><Oggetto>UseCase` con le dipendenze nel costruttore e un solo metodo pubblico
  `execute(command)`. Le dipendenze sono porte, altri casi d'uso (dello stesso contesto, o di un altro che realizza
  per struttura una porta del contesto), l'orologio (`Callable[[], datetime]`) o dataclass di application che
  raggruppano porte e casi d'uso di un passo; mai adapter, sessioni o configurazione.
- Il comando è una dataclass frozen `<Verbo><Oggetto>Command` nello stesso modulo.
- `execute` si legge come una sequenza di passi nominati: decide l'ordine e i casi d'errore,
  delega le regole al domain e l'I/O alle porte.
- Nessun `tenant_id` nei comandi né nei metodi delle porte dei dati posseduti: le porte arrivano già
  legate al tenant (vedi `context-tenancy.md`).
- Un caso d'uso non istanzia adapter e non legge configurazione: tutto arriva dal costruttore.

## Porte

- `application/<contesto>/ports.py`: `typing.Protocol` con suffisso `Port`.
- Una porta dice il bisogno nel linguaggio del contesto (`read_balance`, `place_market_order`),
  mai nel linguaggio della tecnologia (`post_exchange_action`, `execute_sql`).
- I tipi in ingresso e uscita di una porta sono tipi del domain o dataclass di application, mai tipi
  di una libreria.
- Gli errori che un adapter può sollevare sono dichiarati in `application/<contesto>/errors.py`
  (es. `ExchangeUnavailableError`, `AccountNotFoundError`), sottoclassi di `ApplicationError`.
  Fanno parte del contratto della porta.

## Comunicazione tra contesti

Niente ponti tra contesti (CLAUDE.md, ADR 0089): il contesto che usa un dato di un altro dichiara le sue porte, con
i suoi errori, nel proprio `ports.py`; le realizza l'adapter della tecnologia che ha il dato, nella sua cartella, oppure
un caso d'uso esposto dell'altro contesto che la soddisfa per struttura (per esempio `AskFlowAgentUseCase` di `agent`
dietro `FlowAgentPort` di `flows`); la sequenza sta nel caso d'uso e `bootstrap.py` solo collega. Nessuna classe
`*Bridge*` o `<X>From<Y>` che realizzi la porta di un contesto chiamando un altro. Nessun import fra i contesti di
application, tranne `tenancy` (contratto di import-linter).

## Test

Unit test in `tests/unit/application/<contesto>/test_<caso_d_uso>.py`: si costruisce il caso d'uso
con gli adapter finti di `tests/fakes/` e si verifica ogni ramo, compresi gli errori delle porte.

# ADR universo-automatico-degli-asset-per-volume — Universo automatico degli asset per volume, aggiornato nel ciclo e conservato per flusso

- Stato: proposta (27 dicembre 2026)
- Requisiti: US 829 R7.2.4, Task 864; R1.1.2, R1.1.3, R1.1.9
- Collegate: ADR 0094 (ciclo in `flows`), ADR 0104 (grafo del ciclo), ADR orario-fisso-dei-cicli-sulla-griglia-dall-epoca;
  `.claude/rules/context-flows.md`, `.claude/rules/tech-hyperliquid.md`, `.claude/rules/tech-sqlalchemy.md`,
  `.claude/rules/context-tenancy.md`, `.claude/rules/tech-dashboard.md`, `.claude/rules/tech-mcp.md`
- Verifica: prova

## Contesto e problema

Oggi gli asset di un flusso sono una lista scelta a mano. R7.2.4 chiede, per ogni tipo di strategia, un universo
automatico: i primi N asset negoziabili sul conto per volume degli ultimi G giorni chiusi, fra quelli quotati da almeno
E giorni, aggiornato ogni settimana.

## Fattori decisionali

- R7.2.4 (proprietario), per intero; vincolo del proprietario del 27 dicembre 2026: nulla di ciò che c'è ora cambia
  comportamento: un flusso senza universo resta a lista, come oggi.
- Vincolo del proprietario sulla dashboard: nessuna UI inventata, solo componenti e forme esistenti.
- `CLAUDE.md`: regole di business nel domain; una tecnologia per cartella adapter; RLS su ogni dato del tenant;
  `bootstrap.py` senza decisioni.
- R1.1.2: un asset sta in al più un flusso non archiviato dello stesso conto.

## Opzioni considerate

### 1. Universo calcolato nel ciclo e conservato in una tabella per flusso

All'inizio del ciclo, se è il primo ciclo del flusso o il primo dopo il lunedì 00:00 UTC successivo all'ultimo
aggiornamento, il ciclo ricalcola l'universo da una porta dei dati di mercato e lo salva; gli asset del ciclo sono
quelli dell'universo corrente.

- Pro: l'aggiornamento segue i cicli come chiede il requisito; lo storico degli aggiornamenti dà entrati e usciti.
- Contro: una tabella nuova con la sua migrazione.

### 2. Universo ricalcolato da un lavoro pianificato separato

- Contro: un secondo orario da tenere allineato al ciclo; l'asset uscito si chiuderebbe fuori dal ciclo.

## Esito della decisione

Scelta: **opzione 1**.

### Conseguenze

- **Configurazione versionata.** La scelta degli asset è «Lista» (come oggi) o «Universo automatico» con N (1-100,
  predefinito 34), G (7-90, predefinito 30), E (0-365, predefinita 90); errori tipizzati con motivo («numero di asset da 1
  a 100»). Una configurazione senza il campo è a lista: nessuna migrazione dei flussi esistenti.
- **Domain di `flows`.** La regola di scelta (somma per giorno di chiusura per volume sugli ultimi G giorni chiusi,
  età minima, pari volume in ordine alfabetico, esclusi i non negoziabili sul conto e gli asset di altri flussi dello
  stesso conto, si prende il successivo), la regola dell'aggiornamento settimanale (primo ciclo del flusso, poi primo
  ciclo dal lunedì 00:00 UTC) ed entrati e usciti.
- **Dati di mercato.** Una porta dichiarata in `application/flows/ports.py` dà, per il conto, gli asset negoziabili con
  i volumi giornalieri in valuta degli ultimi G giorni chiusi e la data di quotazione; la realizza l'adapter Hyperliquid
  con le candele giornaliere. Un errore dell'exchange è un errore tipizzato della porta.
- **Persistenza.** Tabella degli universi per flusso (istante dell'aggiornamento, lista, entrati, usciti) con migrazione
  Alembic e row level security del tenant; la lettura dà l'universo corrente e l'ultimo aggiornamento.
- **Ciclo.** Il ricalcolo è il primo lavoro del ciclo, prima delle fonti: gli asset del ciclo sono quelli dell'universo.
  Un asset uscito con una posizione aperta si chiude nello stesso ciclo con il motivo «uscito dall'universo», nuovo
  motivo di chiusura nello storico. Se il calcolo fallisce resta la lista precedente e il ciclo registra «universo non
  aggiornato: volumi non disponibili»; al primo ciclo senza lista precedente il ciclo non decide e lo registra.
- **Conflitto degli asset (R1.1.2).** Per un flusso a universo gli asset impegnati sono quelli del suo universo corrente.
- **API e strumenti MCP.** Creazione e modifica con l'universo e i parametri; lettura del flusso e del suo stato con la
  lista corrente, ultimo e prossimo aggiornamento, entrati e usciti; la lista di oggi per un conto e dei parametri si
  chiede anche prima di creare il flusso (posto, asset, volume, età).
- **Dashboard**, solo con componenti esistenti: nella sezione Asset la scelta fra «Lista» e «Universo automatico», con i
  tre parametri e pulsante info, e «Mostra la lista di oggi»; Panoramica con «34 asset, aggiornato lunedì 15/12 alle
  00:00, prossimo 22/12», entrati, usciti e lista completa a richiesta; Posizioni chiuse con il motivo «uscito
  dall'universo».
- **Specifiche.** `.feature` di R7.2.4 sotto `specs/E7-tipi-di-strategia-e-catena-decisionale/F7.2-strategie-classiche/`,
  una cartella per sistema.

## Ulteriori informazioni

- US 829 R7.2.4; Feature F7.2 (659), Epic E7 (646).

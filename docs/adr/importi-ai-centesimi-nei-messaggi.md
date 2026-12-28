# ADR importi-ai-centesimi-nei-messaggi — Importi dei messaggi arrotondati ai centesimi, quattro cifre significative sotto l'unità

- Stato: proposta (16 dicembre 2026)
- Requisiti: Bug 836; R3.5.4, R1.1.7
- Sostituisce: ADR 0077 nel punto «tutte quelle significative oltre la seconda» di `money_text`
- Collegate: ADR 0077; ADR stato-del-flusso-in-ogni-notifica, ADR resa-della-notifica-per-telegram-ed-email
- Verifica: prova

## Contesto e problema

`money_text` (ADR 0077) scrive almeno i centesimi e tutte le cifre significative oltre la seconda, perché un importo
piccolo non diventi zero. Un valore calcolato, come l'equity del flusso, porta però tutte le cifre della precisione
di `Decimal`: la notifica del 16 dicembre 2026 su «Studio 14» scrive «8353,32058137512803990000001 USDC». Va deciso
quante cifre scrive un importo in un messaggio.

## Fattori decisionali

- ADR 0077 (accettata): virgola decimale, intero senza decimali, almeno i centesimi, un importo piccolo non diventa
  zero; un solo modulo `domain/italian_text.py` per tutti i messaggi.
- Proprietario, 16 dicembre 2026 («Ok procedi» al Bug dei numeri non arrotondati).
- L'API resta con gli importi esatti (ADR 0018).

## Opzioni considerate

1. **Centesimi da un'unità in su, al più quattro cifre significative sotto l'unità.** Arrotondamento a metà verso
   l'alto; dopo l'arrotondamento un importo intero si scrive senza decimali e uno con decimali almeno ai centesimi.
   - Pro: «8353,32», «4,20», «2», «0,0123» restano come negli scenari; nessun importo piccolo diventa zero.
   - Contro: un importo sopra l'unità perde le frazioni di centesimo nel messaggio (restano nell'API).
2. Arrotondare solo nella riga dello stato del flusso: lascia lo stesso difetto negli altri messaggi. Scartata.
3. Sempre due decimali: scartata già dall'ADR 0077 (gli importi piccoli diventano zero).

## Esito della decisione

Scelta: **opzione 1**, in `money_text`, così vale per ogni messaggio in italiano. `number_text` (percentuali,
quantità, soglie) non cambia.

### Conseguenze

- Cambiano solo i messaggi con importi oltre i centesimi sopra l'unità o con più di quattro cifre significative sotto.
- L'ADR 0077 resta accettata per il resto.

## Prove

- Unit test di `money_text`: 8353,32058137512803990000001 diventa 8353,32; 4,2 resta 4,20; 2 resta 2; 0,0123 resta
  0,0123; 0,000123456 diventa 0,0001235; 2,999 diventa 3; −25,5 resta −25,50.
- Scenario in R3.5.4: la riga dello stato del flusso con un valore a molte cifre si legge ai centesimi.

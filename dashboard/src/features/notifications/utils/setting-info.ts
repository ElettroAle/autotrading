/**
 * The texts of the info buttons beside the types of event that need one, all in one place: what the event is, the
 * channels it reaches and its default (ADR messaggio-di-un-agente-come-tipo-di-evento-del-conto, ADR
 * informazioni-sui-campi-di-configurazione).
 */
export const EVENT_INFO: Readonly<Partial<Record<string, string>>> = {
  'messaggio di un agente':
    'Notifica con titolo e testo che un agente esterno ti manda attraverso il server MCP. Va sui canali che scegli qui, per tutto il conto: nessuna eccezione per flusso. Predefinito: Telegram; resta comunque nella campanella.',
};

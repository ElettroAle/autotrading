import type { FlowUniverse } from '../api/get-flow-universe';

// The universe is updated on Mondays at 00:00 UTC: its days and times read in UTC, whatever the zone of the browser.
const WEEKDAY = new Intl.DateTimeFormat('it-IT', { weekday: 'long', timeZone: 'UTC' });
const DAY_AND_MONTH = new Intl.DateTimeFormat('it-IT', {
  day: '2-digit',
  month: '2-digit',
  timeZone: 'UTC',
});
const HOURS_AND_MINUTES = new Intl.DateTimeFormat('it-IT', {
  hour: '2-digit',
  minute: '2-digit',
  timeZone: 'UTC',
});

const dayOf = (instant: string): string => DAY_AND_MONTH.format(new Date(instant));

/**
 * The universe in one line, «34 asset, aggiornato lunedì 15/12 alle 00:00, prossimo 22/12»; before the first cycle,
 * how many assets it will have (R7.2.4).
 */
export const universeSummaryOf = (universe: FlowUniverse): string => {
  if (universe.updated_at === null || universe.next_update === null) {
    return `${universe.parameters.size} asset, scelti al primo ciclo`;
  }
  const updated = new Date(universe.updated_at);
  return `${universe.assets.length} asset, aggiornato ${WEEKDAY.format(updated)} ${dayOf(universe.updated_at)} alle ${HOURS_AND_MINUTES.format(updated)}, prossimo ${dayOf(universe.next_update)}`;
};

/** A list of assets as a line of text; none says so. */
export const assetsText = (assets: readonly string[]): string =>
  assets.length === 0 ? 'nessuno' : assets.join(', ');

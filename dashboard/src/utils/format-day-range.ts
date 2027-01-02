const SHORT_DAY = new Intl.DateTimeFormat('it-IT', {
  day: 'numeric',
  month: 'short',
  timeZone: 'UTC',
});

/** The days of a period between two instants, «1 ott – 31 ott»: the end is excluded, so its last day is the one before. */
export const formatDayRange = (since: string, until: string): string =>
  `${SHORT_DAY.format(new Date(since))} – ${SHORT_DAY.format(new Date(Date.parse(until) - 1))}`;

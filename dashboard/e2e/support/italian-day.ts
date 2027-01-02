const MONTHS: Readonly<Record<string, string>> = {
  marzo: '03',
  giugno: '06',
  luglio: '07',
  ottobre: '10',
};

/** A day as a scenario writes it, «1 giugno 2026», as a date field takes it. */
export const dayOf = (day: number, month: string, year: number): string =>
  `${year}-${MONTHS[month] ?? ''}-${String(day).padStart(2, '0')}`;

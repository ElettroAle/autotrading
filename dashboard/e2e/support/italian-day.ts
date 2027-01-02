const MONTHS = [
  'gennaio',
  'febbraio',
  'marzo',
  'aprile',
  'maggio',
  'giugno',
  'luglio',
  'agosto',
  'settembre',
  'ottobre',
  'novembre',
  'dicembre',
];

const twoDigits = (value: number): string => String(value).padStart(2, '0');

const monthNumber = (month: string): number => {
  const index = MONTHS.indexOf(month);
  if (index < 0) {
    throw new Error(`mese sconosciuto: ${month}`);
  }
  return index + 1;
};

/** A day as a scenario writes it, «1 giugno 2026», as a date field takes it. */
export const dayOf = (day: number, month: string, year: number): string =>
  `${year}-${twoDigits(monthNumber(month))}-${twoDigits(day)}`;

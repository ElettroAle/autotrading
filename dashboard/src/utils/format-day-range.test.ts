import { formatDayRange } from './format-day-range';

describe('formatDayRange', () => {
  it('writes the first and the last day of a period whose end is excluded', () => {
    expect(formatDayRange('2026-10-01T00:00:00Z', '2026-11-01T00:00:00Z')).toBe('1 ott – 31 ott');
  });

  it('writes the day of the end when the period ends within it', () => {
    expect(formatDayRange('2026-10-01T09:00:00Z', '2026-10-03T09:00:00Z')).toBe('1 ott – 3 ott');
  });
});

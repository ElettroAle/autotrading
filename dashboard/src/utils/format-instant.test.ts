import {
  formatInstant,
  formatInstantWithUtc,
  formatMinute,
  formatTimeOfDay,
} from './format-instant';

describe('formatInstant', () => {
  it('writes an instant of the API in Italian, in the time zone of the browser', () => {
    expect(formatInstant('2026-11-14T09:07:00Z')).toBe('14/11/2026, 10:07:00');
  });
});

// R1.1.9: the next cycle in the time of the browser, with its hours and minutes UTC between brackets.
describe('formatInstantWithUtc', () => {
  it('writes an instant in the time zone of the browser and its hours and minutes UTC', () => {
    expect(formatInstantWithUtc('2026-12-16T00:00:00Z')).toBe('16/12/2026, 01:00:00 (00:00 UTC)');
    expect(formatInstantWithUtc('2026-07-16T23:05:00Z')).toBe('17/07/2026, 01:05:00 (23:05 UTC)');
  });
});

describe('formatTimeOfDay', () => {
  it('writes only the time of an instant of the API, in the time zone of the browser', () => {
    expect(formatTimeOfDay('2026-11-14T09:07:00Z')).toBe('10:07:00');
  });
});

// ADR periodo-al-minuto: an end of an interval shows its date and its time, «16/11 09:15».
describe('formatMinute, ADR periodo-al-minuto', () => {
  it('writes the day, the month and the minute of an instant, in the time zone of the browser', () => {
    expect(formatMinute('2026-11-16T08:15Z')).toBe('16/11 09:15');
  });
});

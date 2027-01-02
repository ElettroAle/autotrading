import type { Trial } from '../api/trial-schemas';

import { drawdownText, progressOf, returnText, winRateText } from './trial-figures';

describe('the figures of a trial', () => {
  it('tell what is missing', () => {
    expect(returnText(null)).toBe('non disponibile');
    expect(drawdownText(null)).toBe('non disponibile');
    expect(winRateText(null)).toBe('non disponibile');
  });

  it('write the deepest fall with its minus, and no fall without', () => {
    expect(drawdownText('9.1')).toBe('-9,10%');
    expect(drawdownText('0.00')).toBe('0,00%');
  });

  it('counts the cycles done over those of the trial, none over none', () => {
    expect(progressOf({ cycles_done: 31, cycles_total: 50 } as Trial)).toBe(62);
    expect(progressOf({ cycles_done: 0, cycles_total: 0 } as Trial)).toBe(0);
  });
});

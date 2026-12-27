import type { FlowUniverse } from '../api/get-flow-universe';

import { assetsText, universeSummaryOf } from './universe-summary';

const UPDATED: FlowUniverse = {
  parameters: { size: 34, volume_days: 30, minimum_age_days: 90 },
  updated_at: '2025-12-15T00:00:00Z',
  next_update: '2025-12-22T00:00:00Z',
  assets: Array.from({ length: 34 }, (_, index) => `A${String(index)}`),
  entered: ['SUI'],
  exited: ['ARB'],
};

describe('universeSummaryOf', () => {
  // R7.2.4: the days and the time of the updates read in UTC, as the universe is updated on Mondays at 00:00 UTC.
  it('says how many assets, when the universe was updated and when it will be, in UTC', () => {
    expect(universeSummaryOf(UPDATED)).toBe(
      '34 asset, aggiornato lunedì 15/12 alle 00:00, prossimo 22/12',
    );
  });

  it('says how many assets the first cycle will choose before it', () => {
    expect(universeSummaryOf({ ...UPDATED, updated_at: null, next_update: null, assets: [] })).toBe(
      '34 asset, scelti al primo ciclo',
    );
  });
});

describe('assetsText', () => {
  it('reads a list of assets as a line, and none as none', () => {
    expect(assetsText(['SUI', 'ARB'])).toBe('SUI, ARB');
    expect(assetsText([])).toBe('nessuno');
  });
});

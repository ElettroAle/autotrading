import type { StrategyChoice } from '@/types/trial-changes';

import { changesBetween, changesInSearch, hasChanges, searchOfChanges } from './trial-changes';

const SAVED: StrategyChoice = {
  strategy: 'forza_relativa',
  preset: '',
  parameters: { forti: '5', soglia: '0.5' },
  assets: ['BTC', 'ETH'],
};

describe('changesBetween', () => {
  it('finds nothing in the same choice, whatever the comma and the order of the assets', () => {
    const chosen = {
      ...SAVED,
      parameters: { forti: ' 5 ', soglia: '0,5' },
      assets: ['ETH', 'BTC'],
    };

    expect(hasChanges(changesBetween(SAVED, chosen))).toBe(false);
  });

  it('keeps only the parameters changed', () => {
    const chosen = { ...SAVED, parameters: { forti: '4', soglia: '0.5' } };

    expect(changesBetween(SAVED, chosen)).toEqual({ parameters: { forti: '4' } });
  });

  it('sends every parameter of another strategy or preset', () => {
    const other = { ...SAVED, strategy: 'momentum', parameters: { forti: '5' } };
    const preset = { ...SAVED, preset: 'prudente' };

    expect(changesBetween(SAVED, other)).toEqual({
      strategy: 'momentum',
      parameters: { forti: '5' },
    });
    expect(changesBetween(SAVED, preset)).toEqual({
      preset: 'prudente',
      parameters: SAVED.parameters,
    });
  });

  it('sends the assets changed, never an empty list', () => {
    expect(changesBetween(SAVED, { ...SAVED, assets: ['BTC'] })).toEqual({
      parameters: {},
      assets: ['BTC'],
    });
    expect(changesBetween(SAVED, { ...SAVED, assets: [] })).toEqual({ parameters: {} });
  });
});

describe('the changes in the address', () => {
  it('come back as they went', () => {
    const changes = {
      strategy: 'momentum',
      preset: 'prudente',
      parameters: { forti: '4', deboli: '' },
      assets: ['BTC', 'ETH'],
    };

    expect(changesInSearch(searchOfChanges(changes))).toEqual(changes);
  });

  it('are nothing in an address without them', () => {
    expect(changesInSearch(new URLSearchParams('flow=1'))).toEqual({ parameters: {} });
  });
});

import type { StrategyChoice } from '@/types/trial-changes';

import {
  changesBetween,
  changesInSearch,
  changesOfTrial,
  hasChanges,
  savedChoiceOf,
  searchOfChanges,
  textsOf,
} from './trial-changes';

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

describe('textsOf', () => {
  it('writes a parameter left empty as a blank text', () => {
    expect(textsOf({ forti: '4', take_profit: null })).toEqual({ forti: '4', take_profit: '' });
  });
});

describe('savedChoiceOf', () => {
  const saved = {
    classic_strategy: { strategy: 'forza_relativa', preset: null, parameters: { forti: '5' } },
    assets: ['BTC'],
    asset_universe: null,
  };

  it('is the strategy of the saved flow with its assets', () => {
    expect(savedChoiceOf(saved)).toEqual({
      strategy: 'forza_relativa',
      preset: '',
      parameters: { forti: '5' },
      assets: ['BTC'],
    });
  });

  it('has no asset for a flow on the automatic universe, nor a strategy without a classic one', () => {
    expect(savedChoiceOf({ ...saved, classic_strategy: null, asset_universe: {} })).toEqual({
      strategy: '',
      preset: '',
      parameters: {},
      assets: [],
    });
  });
});

describe('changesOfTrial', () => {
  const unchanged = { classic_strategy: null, preset: null, parameters: {}, assets: null };

  it('is nothing for a trial of the saved version', () => {
    expect(changesOfTrial(unchanged)).toEqual({ parameters: {} });
    expect(hasChanges(changesOfTrial(unchanged))).toBe(false);
  });

  it('is what the trial changed, its parameters as text', () => {
    const changed = {
      classic_strategy: 'momentum',
      preset: 'prudente',
      parameters: { forti: '4', deboli: null },
      assets: ['BTC'],
    };

    expect(changesOfTrial(changed)).toEqual({
      strategy: 'momentum',
      preset: 'prudente',
      parameters: { forti: '4', deboli: '' },
      assets: ['BTC'],
    });
    expect(hasChanges(changesOfTrial(changed))).toBe(true);
  });
});

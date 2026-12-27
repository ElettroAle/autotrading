import { describe, expect, it } from 'vitest';

import { deciderLabel, STRATEGY_KIND_CHOICES, strategyKindLabel } from './strategy-kind';

describe('strategyKindLabel', () => {
  it.each([
    ['discrezionale', 'Discrezionale'],
    ['classica', 'Classica'],
    ['a_regole', 'A regole'],
    ['futuro', 'futuro'],
  ])('names the kind %s as %s', (kind, label) => {
    expect(strategyKindLabel(kind)).toBe(label);
  });

  it('offers every kind to filter by, in the order of the form', () => {
    expect(STRATEGY_KIND_CHOICES.map((choice) => choice.label)).toEqual([
      'Discrezionale',
      'Classica',
      'A regole',
    ]);
  });
});

describe('deciderLabel', () => {
  it('names a discretionary flow by its kind alone', () => {
    expect(deciderLabel({ kind: 'discrezionale' })).toBe('Discrezionale');
  });

  it('names a classic flow by kind, strategy and preset', () => {
    expect(
      deciderLabel({
        kind: 'classica',
        strategy: 'Forza relativa',
        preset: '14 giorni, 34 asset, 5 contro 5',
      }),
    ).toBe('Classica · Forza relativa · 14 giorni, 34 asset, 5 contro 5');
  });

  it('says a classic flow whose values differ from its preset is modified', () => {
    expect(
      deciderLabel({ kind: 'classica', strategy: 'Forza relativa', preset: 'p', modified: true }),
    ).toBe('Classica · Forza relativa · p · modificata');
  });
});

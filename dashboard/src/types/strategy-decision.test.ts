import { RELATIVE_STRENGTH_DECISION } from '@/testing/mocks/classic-strategies';

import { strategyDecisionOf } from './strategy-decision';

describe('strategyDecisionOf', () => {
  it('reads the decision of a classic strategy from a document of the cycle', () => {
    expect(
      strategyDecisionOf({ decisione_della_strategia: RELATIVE_STRENGTH_DECISION })?.strategia,
    ).toBe('Forza relativa');
  });

  it('finds none in a document of the agent', () => {
    expect(strategyDecisionOf({ risposta: '', decisioni: [] })).toBeUndefined();
  });
});

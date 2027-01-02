import { fakeTrials, listedTrialOf, trialDetailOf } from '@/testing/mocks/trials';

import { isOpen, listedTrialSchema, trialCycleSchema, trialDetailSchema } from './trial-schemas';

const trial = (status: 'in coda' | 'conclusa') =>
  fakeTrials.add('anna', { id: 'flow-alfa', name: 'alfa' }, { status });

describe('the schemas of the trials', () => {
  it('read a trial of the list, open while it may still simulate cycles', () => {
    const [queued, completed] = [trial('in coda'), trial('conclusa')].map((each) =>
      listedTrialSchema.parse(listedTrialOf(each)),
    );

    expect([queued && isOpen(queued), completed && isOpen(completed)]).toEqual([true, false]);
  });

  it('read the detail, and refuse an amount that is not a text', () => {
    const detail = trialDetailOf(trial('conclusa'), () => true);

    expect(trialDetailSchema.parse(detail).equity).toHaveLength(3);
    expect(
      trialDetailSchema.safeParse({ ...detail, trial: { ...detail.trial, capital: 1 } }).success,
    ).toBe(false);
  });

  it('read a cycle with the direction of none but an opening', () => {
    const cycle = {
      planned_at: '2026-10-01T00:00:00Z',
      outcome: 'concluso',
      decisions: [{ asset: 'BTC', action: 'mantieni', direction: null, reasoning: 'stabile' }],
      failure: null,
      model_cost_usd: null,
    };

    expect(trialCycleSchema.parse(cycle)).toEqual(cycle);
  });
});

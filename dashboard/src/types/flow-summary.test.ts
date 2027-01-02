import { flowSummarySchema } from './flow-summary';

describe('flowSummarySchema', () => {
  it('reads what every list of flows needs of one', () => {
    const flow = {
      id: 'flow-alfa',
      name: 'alfa',
      status: 'attivo',
      assets: ['BTC'],
      allocated_capital: null,
      classic_strategy: null,
    };

    expect(flowSummarySchema.parse({ ...flow, other: 1 })).toEqual(flow);
    expect(flowSummarySchema.safeParse({ ...flow, assets: null }).success).toBe(false);
  });
});

import {
  comparedFlowsIn,
  comparedTrialsIn,
  withComparedFlows,
  withToggledFlow,
  withToggledTrial,
} from './compared-flows';

describe('comparedFlowsIn', () => {
  it('reads the flows from the repeated parameter, in their order', () => {
    expect(comparedFlowsIn(new URLSearchParams('flow=b&period=7d&flow=a'))).toEqual(['b', 'a']);
  });

  it('keeps each flow once, however many are chosen', () => {
    const flows = Array.from({ length: 40 }, (_, index) => `f${index}`);
    const search = new URLSearchParams(['f0', ...flows].map((id) => ['flow', id]));

    expect(comparedFlowsIn(search)).toEqual(flows);
  });

  it('ignores an empty parameter', () => {
    expect(comparedFlowsIn(new URLSearchParams('flow=&flow=a'))).toEqual(['a']);
  });
});

describe('withComparedFlows', () => {
  it('replaces the flows and keeps the other parameters', () => {
    const next = withComparedFlows(new URLSearchParams('period=30d&flow=old'), ['a', 'b']);

    expect(next.toString()).toBe('period=30d&flow=a&flow=b');
  });

  it('leaves no parameter without flows', () => {
    expect(withComparedFlows(new URLSearchParams('period=7d&flow=a'), []).toString()).toBe(
      'period=7d',
    );
  });

  it('does not change the search it receives', () => {
    const current = new URLSearchParams('flow=a');

    withComparedFlows(current, ['b']);

    expect(current.toString()).toBe('flow=a');
  });
});

it('adds an id not chosen and leaves out a chosen one', () => {
  const chosen = withToggledTrial(withToggledFlow(new URLSearchParams(), 'a'), 'b');

  expect([comparedFlowsIn(chosen), comparedTrialsIn(chosen)]).toEqual([['a'], ['b']]);
  expect(comparedTrialsIn(withToggledTrial(chosen, 'b'))).toEqual([]);
});

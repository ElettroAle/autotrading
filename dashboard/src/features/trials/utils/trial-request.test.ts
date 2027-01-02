import { changesRequestOf, periodOf, trialRequestOf } from './trial-request';

const NOW = Date.parse('2026-11-16T09:00:00Z');

const VALUES = { period: '1m', from: '', to: '', capital: '8000', slippage: '0,1' } as const;

describe('periodOf', () => {
  it('counts the days of a button back from the hour', () => {
    expect(periodOf(VALUES, NOW)).toEqual({
      since: '2026-10-17T09:00:00.000Z',
      until: '2026-11-16T09:00:00.000Z',
    });
  });

  it('takes the written days, the last one included and never past now', () => {
    const dates = { ...VALUES, period: 'dates', from: '2026-10-01', to: '2026-10-31' } as const;

    expect(periodOf(dates, NOW)).toEqual({
      since: '2026-10-01T00:00:00.000Z',
      until: '2026-11-01T00:00:00.000Z',
    });
    expect(periodOf({ ...dates, to: '2026-11-16' }, NOW)?.until).toBe('2026-11-16T09:00:00.000Z');
  });

  it('waits for both days', () => {
    expect(periodOf({ ...VALUES, period: 'dates', from: '2026-10-01' }, NOW)).toBeUndefined();
    expect(periodOf({ ...VALUES, period: 'dates', to: '2026-10-01' }, NOW)).toBeUndefined();
    expect(trialRequestOf({ ...VALUES, period: 'dates' }, { parameters: {} }, NOW)).toBeUndefined();
  });
});

describe('trialRequestOf', () => {
  it('sends the money and the slippage with a point, and leaves out the blank ones', () => {
    expect(trialRequestOf(VALUES, { parameters: {} }, NOW)).toMatchObject({
      capital: '8000',
      slippage_percent: '0.1',
    });
    const blank = trialRequestOf(
      { ...VALUES, capital: '', slippage: ' ' },
      { parameters: {} },
      NOW,
    );
    expect(Object.keys(blank ?? {})).toEqual(['since', 'until']);
  });

  it('sends the changes as the API names them, a blank parameter as empty', () => {
    const changes = {
      strategy: 'momentum',
      preset: 'prudente',
      parameters: { forti: '0,5', deboli: '' },
      assets: ['BTC'],
    };

    expect(changesRequestOf(changes)).toEqual({
      classic_strategy: 'momentum',
      preset: 'prudente',
      parameters: { forti: '0.5', deboli: null },
      assets: ['BTC'],
    });
  });
});

import { DAY_MS, HOUR_MS, MINUTE_MS } from './durations';

describe('the durations in milliseconds', () => {
  it('are a minute, an hour and a day', () => {
    expect([MINUTE_MS, HOUR_MS, DAY_MS]).toEqual([60_000, 3_600_000, 86_400_000]);
  });
});

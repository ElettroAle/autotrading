import { renderHook } from '@testing-library/react';

import { useFixedHour } from './use-fixed-hour';

describe('useFixedHour', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('is the start of the hour of the opening, and stays while the minutes pass', () => {
    vi.useFakeTimers({ now: new Date('2026-11-16T09:40:00Z') });
    const { result, rerender } = renderHook(() => useFixedHour());

    vi.setSystemTime(new Date('2026-11-16T11:10:00Z'));
    rerender();

    expect(new Date(result.current).toISOString()).toBe('2026-11-16T09:00:00.000Z');
  });
});

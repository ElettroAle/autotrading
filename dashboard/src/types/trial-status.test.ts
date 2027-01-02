import { COMPLETED, isOpenStatus, QUEUED, RUNNING } from './trial-status';

describe('the statuses of a trial', () => {
  it('are open while the trial may still simulate cycles', () => {
    expect([QUEUED, RUNNING, COMPLETED, 'fallita'].map(isOpenStatus)).toEqual([
      true,
      true,
      false,
      false,
    ]);
  });
});

import { TrialBadge } from '@/components/ui/trial-badge';
import { formatDayRange } from '@/utils/format-day-range';

import { useOfferedTrials } from '../api/get-compared-equities';
import { useComparedTrials } from '../hooks/use-compared-flow-ids';

/** The completed trials to overlap with the curves of the flows, each marked as a trial (R4.2.4). */
export const OfferedTrials = () => {
  const trials = useOfferedTrials();
  const { chosen, toggle } = useComparedTrials();
  if (trials.data === undefined || trials.data.length === 0) {
    return null;
  }
  return (
    <fieldset className="mt-4">
      <legend className="font-semibold">Prove da sovrapporre</legend>
      {trials.data.map((trial) => (
        <label key={trial.id} className="flex min-h-11 flex-wrap items-center gap-2">
          <input
            type="checkbox"
            checked={chosen.includes(trial.id)}
            onChange={() => toggle(trial.id)}
          />
          <span className="wrap-anywhere">
            {trial.flow_name}, {formatDayRange(trial.since, trial.until)}
          </span>
          <TrialBadge />
        </label>
      ))}
    </fieldset>
  );
};

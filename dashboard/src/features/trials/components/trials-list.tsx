import { Link, useSearchParams } from 'react-router';

import { Card } from '@/components/ui/card';
import { PRIMARY_COMMAND } from '@/components/ui/commands';
import { ErrorMessage } from '@/components/ui/error-message';
import { Loading } from '@/components/ui/loading';
import { paths } from '@/config/paths';
import { useSearchChange } from '@/hooks/use-search-change';
import { comparedTrialsIn, withComparedTrials } from '@/utils/compared-flows';
import { formatDayRange } from '@/utils/format-day-range';
import { gainTone } from '@/utils/gain-tone';

import { useTrials } from '../api/get-trials';
import { COMPLETED, isOpen, type ListedTrial } from '../api/trial-schemas';
import { drawdownText, isModified, returnText } from '../utils/trial-figures';

import { TrialProgress } from './trial-progress';

type Choice = {
  readonly chosen: readonly string[];
  readonly toggle: (trialId: string) => void;
};

const Outcome = ({ trial }: { readonly trial: ListedTrial }) => {
  if (isOpen(trial)) {
    return <TrialProgress trial={trial} />;
  }
  if (trial.status === COMPLETED) {
    return (
      <p className="text-sm text-slate-600">
        {formatDayRange(trial.since, trial.until)} · calo massimo{' '}
        {drawdownText(trial.max_drawdown_percent)}
      </p>
    );
  }
  return (
    <p className="text-sm text-slate-600">
      {formatDayRange(trial.since, trial.until)} · {trial.status}
      {trial.failure === null ? '' : `: ${trial.failure}`}
    </p>
  );
};

const TrialCard = ({ trial, choice }: { readonly trial: ListedTrial; readonly choice: Choice }) => (
  <Card as="li" className="space-y-2">
    <div className="flex items-start justify-between gap-2">
      <Link
        to={paths.trial.getHref(trial.id)}
        className="inline-flex min-h-11 items-center font-semibold text-blue-800 wrap-anywhere hover:underline"
      >
        {trial.flow_name}
      </Link>
      {trial.status === COMPLETED && (
        <span
          aria-label="Rendimento"
          className={`text-lg font-semibold ${gainTone(trial.return_percent)}`}
        >
          {returnText(trial.return_percent)}
        </span>
      )}
    </div>
    {isModified(trial) && <p className="text-sm text-violet-800">con modifiche</p>}
    <Outcome trial={trial} />
    {trial.status === COMPLETED && (
      <label className="inline-flex min-h-11 items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={choice.chosen.includes(trial.id)}
          onChange={() => choice.toggle(trial.id)}
          aria-label={`Confronta ${trial.flow_name}, ${formatDayRange(trial.since, trial.until)}`}
        />
        Confronta
      </label>
    )}
  </Card>
);

const useChosenTrials = (): Choice => {
  const [search] = useSearchParams();
  const changeSearch = useSearchChange();
  const toggle = (trialId: string) =>
    changeSearch((current) => {
      const chosen = comparedTrialsIn(current);
      return withComparedTrials(
        current,
        chosen.includes(trialId) ? chosen.filter((id) => id !== trialId) : [...chosen, trialId],
      );
    });
  return { chosen: comparedTrialsIn(search), toggle };
};

// At the bottom of the screen, within reach of the thumb on a phone.
const CompareBar = ({ chosen }: { readonly chosen: readonly string[] }) => (
  <div className="sticky bottom-0 mt-4 flex items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white p-3 shadow">
    <span className="text-sm text-slate-600">{chosen.length} prove selezionate</span>
    <Link to={paths.trialComparison.getHref(chosen)} className={PRIMARY_COMMAND}>
      Confronta
    </Link>
  </div>
);

/** The trials of the user, the last asked first, and the choice of those to compare (R4.2.4). */
export const TrialsList = () => {
  const trials = useTrials();
  const choice = useChosenTrials();
  if (trials.data === undefined) {
    return trials.isError ? <ErrorMessage error={trials.error} /> : <Loading />;
  }
  // A trial deleted meanwhile is not compared.
  const chosen = choice.chosen.filter((id) => trials.data.some((trial) => trial.id === id));
  return (
    <div className="space-y-3">
      <Link to={paths.newTrial.getHref()} className={`${PRIMARY_COMMAND} w-full justify-center`}>
        Nuova prova
      </Link>
      {trials.data.length === 0 && <p className="text-slate-600">Nessuna prova.</p>}
      <ul aria-label="Prove" className="space-y-3">
        {trials.data.map((trial) => (
          <TrialCard key={trial.id} trial={trial} choice={choice} />
        ))}
      </ul>
      {chosen.length >= 2 && <CompareBar chosen={chosen} />}
    </div>
  );
};

import { CommandButton } from '@/components/ui/command-button';
import { ErrorMessage } from '@/components/ui/error-message';
import { QUEUED, RUNNING } from '@/types/trial-status';

import { useCancelTrial } from '../api/run-trial-commands';
import type { Trial } from '../api/trial-schemas';
import { progressOf } from '../utils/trial-figures';

const STATES: Readonly<Record<string, string>> = {
  [QUEUED]: 'In coda',
  [RUNNING]: 'In corso',
};

/** How far a trial queued or running is, with the command that cancels it (R4.2.4). */
export const TrialProgress = ({ trial }: { readonly trial: Trial }) => {
  const cancel = useCancelTrial();
  const percent = progressOf(trial);
  return (
    <div className="space-y-2">
      <progress
        aria-label={`Avanzamento della prova di ${trial.flow_name}`}
        value={percent}
        max={100}
        className="h-2 w-full"
      />
      <p className="text-sm text-slate-600">
        {STATES[trial.status] ?? trial.status} · {percent}% · puoi chiudere la pagina
      </p>
      <CommandButton
        tone="secondary"
        onClick={() => cancel.mutate(trial.id)}
        disabled={cancel.isPending}
      >
        Annulla la prova
      </CommandButton>
      {cancel.error !== null && (
        <ErrorMessage error={cancel.error} prefix="Annullamento non riuscito" />
      )}
    </div>
  );
};

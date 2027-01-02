import { useState } from 'react';

import { CommandButton } from '@/components/ui/command-button';
import { ConfirmationDialog } from '@/components/ui/confirmation-dialog';
import { CutoffWarning } from '@/components/ui/cutoff-warning';
import { ErrorMessage } from '@/components/ui/error-message';
import { formatUsd } from '@/utils/format-amount';

import type { TrialEstimate, useStartTrial, useTrialEstimate } from '../api/run-trial-commands';

const costText = ({ model_calls, model_cost_usd }: TrialEstimate): string => {
  if (model_calls === 0) {
    return 'nessun costo IA';
  }
  const cost =
    model_cost_usd === null
      ? 'costo IA non stimabile'
      : `costo IA stimato ${formatUsd(model_cost_usd)} USD`;
  return `${model_calls} chiamate al modello · ${cost}`;
};

const Estimate = ({ estimate }: { readonly estimate: TrialEstimate }) => (
  <div aria-label="Stima" role="group" className="text-center text-sm text-slate-600">
    <p>
      {estimate.cycles} cicli · {costText(estimate)}
    </p>
    {estimate.cost_basis !== null && <p>Stima: {estimate.cost_basis}</p>}
    <CutoffWarning warning={estimate.cutoff_warning} />
  </div>
);

type StartBarProps = {
  readonly estimate: ReturnType<typeof useTrialEstimate>;
  readonly start: ReturnType<typeof useStartTrial>;
  readonly onStart: () => void;
};

/** Always at the bottom of the screen: what the trial would cost and the command that starts it. A trial that calls a
 * model is confirmed with its cost before it starts. */
export const StartBar = ({ estimate, start, onStart }: StartBarProps) => {
  const [asking, setAsking] = useState(false);
  const paid = estimate.data !== undefined && estimate.data.model_calls > 0;
  return (
    <div className="sticky bottom-0 space-y-2 bg-slate-50 py-2">
      {estimate.data !== undefined && <Estimate estimate={estimate.data} />}
      {estimate.error !== null && (
        <ErrorMessage error={estimate.error} prefix="Prova non possibile" />
      )}
      {start.error !== null && <ErrorMessage error={start.error} prefix="Avvio non riuscito" />}
      {asking && estimate.data !== undefined && (
        <ConfirmationDialog
          title="Avviare la prova?"
          confirmLabel="Conferma e avvia"
          onConfirm={() => {
            setAsking(false);
            onStart();
          }}
          onCancel={() => setAsking(false)}
          pending={start.isPending}
        >
          <p>
            La prova chiama il modello con la tua chiave e il costo è addebitato dal fornitore:{' '}
            {costText(estimate.data)}.
          </p>
        </ConfirmationDialog>
      )}
      <div className="flex justify-center">
        <CommandButton
          tone="primary"
          disabled={estimate.data === undefined || start.isPending}
          onClick={paid ? () => setAsking(true) : onStart}
        >
          Avvia la prova
        </CommandButton>
      </div>
    </div>
  );
};

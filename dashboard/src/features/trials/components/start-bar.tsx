import { CommandButton } from '@/components/ui/command-button';
import { ErrorMessage } from '@/components/ui/error-message';
import { formatUsd } from '@/utils/format-amount';

import type { useStartTrial, useTrialEstimate } from '../api/run-trial-commands';

const Estimate = ({ cycles, cost }: { readonly cycles: number; readonly cost: string }) => (
  <p aria-label="Stima" className="text-center text-sm text-slate-600">
    {cycles} cicli · {Number(cost) === 0 ? 'nessun costo IA' : `costo IA ${formatUsd(cost)} USD`}
  </p>
);

type StartBarProps = {
  readonly estimate: ReturnType<typeof useTrialEstimate>;
  readonly start: ReturnType<typeof useStartTrial>;
};

/** Always at the bottom of the screen: what the trial would cost and the command that starts it. */
export const StartBar = ({ estimate, start }: StartBarProps) => (
  <div className="sticky bottom-0 space-y-2 bg-slate-50 py-2">
    {estimate.data !== undefined && (
      <Estimate cycles={estimate.data.cycles} cost={estimate.data.model_cost_usd} />
    )}
    {estimate.error !== null && (
      <ErrorMessage error={estimate.error} prefix="Prova non possibile" />
    )}
    {start.error !== null && <ErrorMessage error={start.error} prefix="Avvio non riuscito" />}
    <div className="flex justify-center">
      <CommandButton
        tone="primary"
        type="submit"
        disabled={estimate.data === undefined || start.isPending}
      >
        Avvia la prova
      </CommandButton>
    </div>
  </div>
);

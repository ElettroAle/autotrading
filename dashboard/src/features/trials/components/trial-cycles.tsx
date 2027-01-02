import { useState } from 'react';

import { Card } from '@/components/ui/card';
import { CommandButton } from '@/components/ui/command-button';
import { ErrorMessage } from '@/components/ui/error-message';
import { Loading } from '@/components/ui/loading';
import { formatInstant } from '@/utils/format-instant';

import { CYCLES_PER_PAGE, useTrialCycles } from '../api/get-trials';
import type { Trial, TrialCycle } from '../api/trial-schemas';

const CycleCard = ({ cycle }: { readonly cycle: TrialCycle }) => (
  <Card as="li">
    <p className="font-medium">
      {formatInstant(cycle.planned_at)} · {cycle.outcome}
    </p>
    {cycle.failure !== null && <p className="text-red-700">{cycle.failure}</p>}
    <ul className="text-sm">
      {cycle.decisions.map((decision) => (
        <li key={decision.asset} className="wrap-anywhere">
          <strong>{decision.asset}</strong> {decision.action}
          {decision.direction === null ? '' : ` ${decision.direction}`}: {decision.reasoning}
        </li>
      ))}
    </ul>
  </Card>
);

/** The cycles of the trial with the reasons of their decisions, a page at a time (R4.2.4). */
export const TrialCycles = ({ trial }: { readonly trial: Trial }) => {
  const [page, setPage] = useState(1);
  const cycles = useTrialCycles(trial.id, page);
  if (cycles.data === undefined) {
    return cycles.isError ? <ErrorMessage error={cycles.error} /> : <Loading />;
  }
  return (
    <div className="space-y-2">
      <ul aria-label="Cicli della prova" className="space-y-2">
        {cycles.data.map((cycle) => (
          <CycleCard key={cycle.planned_at} cycle={cycle} />
        ))}
      </ul>
      <div className="flex items-center justify-between gap-2">
        <CommandButton tone="secondary" onClick={() => setPage(page - 1)} disabled={page === 1}>
          Pagina precedente
        </CommandButton>
        <span className="text-sm text-slate-600">Pagina {page}</span>
        <CommandButton
          tone="secondary"
          onClick={() => setPage(page + 1)}
          disabled={page * CYCLES_PER_PAGE >= trial.cycles_done}
        >
          Pagina successiva
        </CommandButton>
      </div>
    </div>
  );
};

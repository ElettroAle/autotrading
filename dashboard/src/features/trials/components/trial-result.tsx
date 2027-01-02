import { useState } from 'react';
import { Link, useNavigate } from 'react-router';

import { TimeLines, curveStyleOf } from '@/components/charts/time-lines';
import { Card } from '@/components/ui/card';
import { CommandButton } from '@/components/ui/command-button';
import { SECONDARY_COMMAND } from '@/components/ui/commands';
import { ConfirmationDialog } from '@/components/ui/confirmation-dialog';
import { ErrorMessage } from '@/components/ui/error-message';
import { Loading } from '@/components/ui/loading';
import { TrialBadge } from '@/components/ui/trial-badge';
import { ViewTabs } from '@/components/ui/view-tabs';
import { paths } from '@/config/paths';
import type { TrialChanges } from '@/types/trial-changes';
import { formatDayRange } from '@/utils/format-day-range';
import { gainTone } from '@/utils/gain-tone';

import { useTrial } from '../api/get-trials';
import { useDeleteTrial } from '../api/run-trial-commands';
import { COMPLETED, isOpen, type Trial, type TrialDetail } from '../api/trial-schemas';
import { drawdownText, returnText, usdcText, winRateText } from '../utils/trial-figures';

import { TrialCycles } from './trial-cycles';
import { TrialPositions } from './trial-positions';
import { TrialProgress } from './trial-progress';

const TABS = [
  { key: 'curve', name: 'Andamento' },
  { key: 'positions', name: 'Posizioni' },
  { key: 'cycles', name: 'Cicli' },
] as const;

type TabKey = (typeof TABS)[number]['key'];

const amountFormat = new Intl.NumberFormat('it-IT', { maximumFractionDigits: 0 });

const chartText = (value: number): string => amountFormat.format(value);

const Headline = ({ trial, detail }: { trial: Trial; detail: TrialDetail }) => {
  const { statistics, equity } = detail;
  const last = equity.at(-1);
  if (statistics === null || last === undefined) {
    return null;
  }
  return (
    <Card as="section" aria-label="Rendimento della prova">
      <p className={`text-4xl font-bold ${gainTone(statistics.return_percent)}`}>
        {returnText(statistics.return_percent)}
      </p>
      <p className="text-sm text-slate-600">
        da {usdcText(trial.capital)} a {usdcText(last.equity)}, commissioni e funding compresi
      </p>
      <p>
        Solo tenere BTC: <strong>{returnText(statistics.btc_return_percent)}</strong>
      </p>
    </Card>
  );
};

const Figures = ({ statistics }: { statistics: NonNullable<TrialDetail['statistics']> }) => (
  <dl aria-label="Statistiche" className="grid grid-cols-2 gap-2">
    {[
      ['Calo massimo', drawdownText(statistics.max_drawdown_percent)],
      ['Operazioni vinte', winRateText(statistics.win_rate_percent)],
      ['Operazioni', String(statistics.operations)],
      ['Commissioni', usdcText(statistics.total_fees)],
    ].map(([name, value]) => (
      <Card key={name}>
        <dt className="text-sm text-slate-600">{name}</dt>
        <dd className="font-semibold">{value}</dd>
      </Card>
    ))}
  </dl>
);

const Curve = ({ equity }: { equity: TrialDetail['equity'] }) => (
  <TimeLines
    label="Andamento della prova contro BTC"
    text={chartText}
    lines={[
      {
        id: 'trial',
        name: 'la prova',
        points: equity.map((point) => ({ plannedAt: point.at, value: Number(point.equity) })),
        ...curveStyleOf(0),
      },
      {
        id: 'btc',
        name: 'BTC',
        points: equity.map((point) => ({
          plannedAt: point.at,
          value: point.btc_value === null ? null : Number(point.btc_value),
        })),
        ...curveStyleOf(1),
      },
    ]}
  />
);

const Views = ({ detail }: { detail: TrialDetail }) => {
  const [tab, setTab] = useState<TabKey>('curve');
  return (
    <section aria-label="Dettaglio della prova">
      <ViewTabs label="Viste della prova" tabs={TABS} current={tab} choose={setTab} />
      {tab === 'curve' && <Curve equity={detail.equity} />}
      {tab === 'positions' && <TrialPositions positions={detail.positions} />}
      {tab === 'cycles' && <TrialCycles trial={detail.trial} />}
    </section>
  );
};

// What the trial changed, so «Riprova» starts from it.
const changesOf = (trial: Trial): TrialChanges => ({
  ...(trial.classic_strategy === null ? {} : { strategy: trial.classic_strategy }),
  ...(trial.preset === null ? {} : { preset: trial.preset }),
  parameters: Object.fromEntries(
    Object.entries(trial.parameters).map(([key, value]) => [key, value ?? '']),
  ),
  ...(trial.assets === null ? {} : { assets: trial.assets }),
});

const Commands = ({ trial }: { trial: Trial }) => {
  const [asking, setAsking] = useState(false);
  const remove = useDeleteTrial();
  const navigate = useNavigate();
  const confirm = async () => {
    await remove.mutateAsync(trial.id);
    await navigate(paths.trials.getHref());
  };
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-2">
        <Link
          to={paths.newTrial.getHref(trial.flow_id, changesOf(trial))}
          className={SECONDARY_COMMAND}
        >
          Riprova con modifiche
        </Link>
        {trial.status === COMPLETED && (
          <Link to={paths.trials.getHref([trial.id])} className={SECONDARY_COMMAND}>
            Confronta
          </Link>
        )}
        <CommandButton tone="destructive" onClick={() => setAsking(true)}>
          Cancella
        </CommandButton>
      </div>
      {asking && (
        <ConfirmationDialog
          title="Cancellare la prova?"
          confirmLabel="Conferma la cancellazione"
          onConfirm={() => void confirm().catch(() => undefined)}
          onCancel={() => setAsking(false)}
          pending={remove.isPending}
          error={remove.error}
        >
          <p>La prova, i suoi cicli e i suoi risultati non si potranno recuperare.</p>
        </ConfirmationDialog>
      )}
    </div>
  );
};

/** A trial: where it stands and, once it left something, its figures, curve, positions and cycles (R4.2.4). */
export const TrialResult = ({ trialId }: { readonly trialId: string }) => {
  const read = useTrial(trialId);
  if (read.data === undefined) {
    return read.isError ? <ErrorMessage error={read.error} /> : <Loading />;
  }
  const { trial, statistics } = read.data;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-xl font-semibold wrap-anywhere">{trial.flow_name}</h2>
        <TrialBadge />
      </div>
      <p className="text-sm text-slate-600">
        {formatDayRange(trial.since, trial.until)} · {trial.status}
      </p>
      {isOpen(trial) && <TrialProgress trial={trial} />}
      {trial.failure !== null && (
        <p role="alert" className="text-red-700">
          {trial.failure}
        </p>
      )}
      {trial.notes.map((note) => (
        <p key={note} className="text-sm text-amber-900">
          {note}
        </p>
      ))}
      <Headline trial={trial} detail={read.data} />
      {statistics !== null && <Figures statistics={statistics} />}
      {statistics !== null && <Views detail={read.data} />}
      <Commands trial={trial} />
    </div>
  );
};

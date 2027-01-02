import { Link, useSearchParams } from 'react-router';

import { CommandButton } from '@/components/ui/command-button';
import { DataTable, type DataTableColumn } from '@/components/ui/data-table';
import { ErrorMessage } from '@/components/ui/error-message';
import { Loading } from '@/components/ui/loading';
import { apiSearchOf, usePeriod, type Period } from '@/components/ui/period-selector/use-period';
import { TaintedBadge } from '@/components/ui/tainted-badge';
import { TrialBadge } from '@/components/ui/trial-badge';
import { paths } from '@/config/paths';
import { useSearchChange } from '@/hooks/use-search-change';
import { withComparedTrials } from '@/utils/compared-flows';
import {
  formatAmount,
  formatPercent,
  formatRate,
  formatRoundedResult,
  formatUsd,
  NOT_AVAILABLE,
} from '@/utils/format-amount';
import { formatDayRange } from '@/utils/format-day-range';
import { strategyKindLabel } from '@/utils/strategy-kind';

import { useFlowRanking, type FlowRankingRow } from '../api/get-flow-ranking';
import { useComparedFlows, type ComparedFlowsChoice } from '../hooks/use-compared-flows';
import { useRankingSort } from '../hooks/use-ranking-sort';
import { sortRanking } from '../utils/sort-ranking';

const orNotAvailable = (text: string | null, format: (value: string) => string): string =>
  text === null ? NOT_AVAILABLE : format(text);

type Comparison = Pick<ComparedFlowsChoice, 'chosen' | 'toggle' | 'chosenTrials' | 'toggleTrial'>;

// A trial shares the flow it is of: its own id tells its row apart.
const trialOf = (row: FlowRankingRow): string | undefined => row.trial_id ?? undefined;

const CompareBox = ({ row, comparison }: { row: FlowRankingRow; comparison: Comparison }) => {
  const trialId = trialOf(row);
  const checked =
    trialId === undefined
      ? comparison.chosen.includes(row.flow_id)
      : comparison.chosenTrials.includes(trialId);
  return (
    <input
      type="checkbox"
      aria-label={`Confronta ${row.flow_name}${trialId === undefined ? '' : ' (prova)'}`}
      checked={checked}
      onChange={() =>
        trialId === undefined ? comparison.toggle(row.flow_id) : comparison.toggleTrial(trialId)
      }
    />
  );
};

const NameCell = ({ row }: { row: FlowRankingRow }) =>
  trialOf(row) === undefined ? (
    row.flow_name
  ) : (
    <span className="inline-flex flex-wrap items-center gap-2">
      {row.flow_name}
      <TrialBadge />
      {row.potentially_tainted === true && <TaintedBadge />}
    </span>
  );

// The kind with the model or the strategy that decides, where the API reports them (R7.1.1); for a trial, its period.
const deciderOf = (row: FlowRankingRow): string => {
  if (row.trial_since != null && row.trial_until != null) {
    return `Prova ${formatDayRange(row.trial_since, row.trial_until)}`;
  }
  return row.strategy_kind == null
    ? NOT_AVAILABLE
    : [strategyKindLabel(row.strategy_kind), row.decider].filter(Boolean).join(' · ');
};

// The values are the API's: the page formats them and sorts them, and computes nothing (ADR 0136). The name comes
// first, the column that stays in view and links the flow (R6.4.4).
const columnsFor = (comparison: Comparison): DataTableColumn<FlowRankingRow>[] => [
  { header: 'Flusso', sortKey: 'name', cell: (row) => <NameCell row={row} /> },
  { header: 'Confronta', cell: (row) => <CompareBox row={row} comparison={comparison} /> },
  { header: 'Tipo', cell: deciderOf },
  {
    header: 'Rendimento',
    sortKey: 'return',
    cell: (row) => orNotAvailable(row.return_percent, formatPercent),
  },
  { header: 'PnL', sortKey: 'pnl', cell: (row) => `${formatRoundedResult(row.pnl)} USDC` },
  {
    header: 'Commissioni',
    sortKey: 'fees',
    cell: (row) => `${formatAmount(row.total_fees)} USDC`,
  },
  {
    header: 'Win rate',
    sortKey: 'win-rate',
    cell: (row) => orNotAvailable(row.win_rate_percent, formatRate),
  },
  { header: 'Operazioni', sortKey: 'operations', cell: (row) => row.operations },
  {
    header: 'Drawdown massimo',
    sortKey: 'drawdown',
    cell: (row) => formatRate(row.max_drawdown_percent),
  },
  {
    header: 'Costo del modello IA',
    sortKey: 'model-cost',
    cell: (row) => `${formatUsd(row.model_cost_usd)} USD`,
  },
];

const CompareLink = ({
  period,
  chosen,
  chosenTrials,
}: {
  period: Period;
  chosen: readonly string[];
  chosenTrials: readonly string[];
}) => (
  <p className="mt-4">
    <Link
      to={paths.comparison.getHref(chosen, apiSearchOf(period), chosenTrials)}
      className="text-blue-800 hover:underline"
    >
      Confronta le curve
    </Link>
  </p>
);

const ChoiceCommands = ({
  shown,
  choose,
}: {
  shown: readonly FlowRankingRow[];
  choose: ComparedFlowsChoice['choose'];
}) => (
  <div className="mb-2 flex flex-wrap gap-2">
    <CommandButton
      tone="secondary"
      onClick={() =>
        choose(
          shown.filter((row) => trialOf(row) === undefined).map((row) => row.flow_id),
          shown.flatMap((row) => trialOf(row) ?? []),
        )
      }
    >
      Seleziona tutti
    </CommandButton>
    <CommandButton tone="secondary" onClick={() => choose([])}>
      Deseleziona tutti
    </CommandButton>
  </div>
);

const RankingTable = ({ rows, period }: { rows: FlowRankingRow[]; period: Period }) => {
  const [sort, sortBy] = useRankingSort();
  const { chosen, toggle, choose, chosenTrials, toggleTrial } = useComparedFlows();
  const sorted = sortRanking(rows, sort);
  return (
    <>
      <p className="mb-2 text-sm text-slate-600">
        Scegli i flussi per confrontarne le equity curve.
      </p>
      <ChoiceCommands shown={sorted} choose={choose} />
      <DataTable
        label="Classifica dei flussi"
        columns={columnsFor({ chosen, toggle, chosenTrials, toggleTrial })}
        rows={sorted}
        rowKey={(row) => trialOf(row) ?? row.flow_id}
        rowHref={(row) => {
          const trialId = trialOf(row);
          return trialId === undefined
            ? paths.flow.getHref(row.flow_id)
            : paths.trial.getHref(trialId);
        }}
        empty="Nessun flusso con cicli nel periodo."
        sort={sort}
        onSort={sortBy}
      />
      {chosen.length + chosenTrials.length > 0 && (
        <CompareLink period={period} chosen={chosen} chosenTrials={chosenTrials} />
      )}
    </>
  );
};

const SHOWN_TRIALS = 'trials';

// Whether the trials are shown lives in the address, so the ranking with them has a link of its own.
const useShownTrials = (): [boolean, (shown: boolean) => void] => {
  const [search] = useSearchParams();
  const changeSearch = useSearchChange();
  const show = (shown: boolean) =>
    changeSearch((current) => {
      if (shown) {
        const next = new URLSearchParams(current);
        next.set(SHOWN_TRIALS, '1');
        return next;
      }
      // A trial hidden is not compared.
      const next = withComparedTrials(current, []);
      next.delete(SHOWN_TRIALS);
      return next;
    });
  return [search.get(SHOWN_TRIALS) === '1', show];
};

/** The ranking of the flows over the period chosen on the page, sortable by any column (R2.4.2), with the completed
 * trials when asked (R4.2.4).
 */
export const FlowRanking = () => {
  const [period] = usePeriod();
  const [withTrials, showTrials] = useShownTrials();
  const ranking = useFlowRanking(period, withTrials);
  if (ranking.isPending && ranking.fetchStatus === 'idle') {
    return <p className="text-slate-500">Scegli l&apos;inizio e la fine dell&apos;intervallo.</p>;
  }
  if (ranking.isPending) {
    return <Loading />;
  }
  // A failed rereading keeps the data already read on the page: the warning is the page's (ADR 0119).
  if (ranking.data === undefined) {
    return <ErrorMessage error={ranking.error} />;
  }
  return (
    <>
      <label className="mb-2 inline-flex min-h-11 items-center gap-2">
        <input
          type="checkbox"
          role="switch"
          checked={withTrials}
          onChange={(event) => showTrials(event.target.checked)}
        />
        Mostra anche le prove
      </label>
      <RankingTable rows={ranking.data} period={period} />
    </>
  );
};

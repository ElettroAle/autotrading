import { Link } from 'react-router';

import { CommandButton } from '@/components/ui/command-button';
import { DataTable, type DataTableColumn } from '@/components/ui/data-table';
import { ErrorMessage } from '@/components/ui/error-message';
import { Loading } from '@/components/ui/loading';
import { apiSearchOf, usePeriod, type Period } from '@/components/ui/period-selector/use-period';
import { paths } from '@/config/paths';
import {
  formatAmount,
  formatPercent,
  formatRate,
  formatRoundedResult,
  formatUsd,
} from '@/utils/format-amount';
import { strategyKindLabel } from '@/utils/strategy-kind';

import { useFlowRanking, type FlowRankingRow } from '../api/get-flow-ranking';
import { useComparedFlows, type ComparedFlowsChoice } from '../hooks/use-compared-flows';
import { useRankingSort } from '../hooks/use-ranking-sort';
import { sortRanking } from '../utils/sort-ranking';

const NOT_AVAILABLE = 'non disponibile';

const orNotAvailable = (text: string | null, format: (value: string) => string): string =>
  text === null ? NOT_AVAILABLE : format(text);

type Comparison = Pick<ComparedFlowsChoice, 'chosen' | 'toggle'>;

const CompareBox = ({ row, comparison }: { row: FlowRankingRow; comparison: Comparison }) => {
  const checked = comparison.chosen.includes(row.flow_id);
  return (
    <input
      type="checkbox"
      aria-label={`Confronta ${row.flow_name}`}
      checked={checked}
      onChange={() => comparison.toggle(row.flow_id)}
    />
  );
};

// The kind with the model or the strategy that decides, where the API reports them (R7.1.1).
const deciderOf = (row: FlowRankingRow): string =>
  row.strategy_kind == null
    ? NOT_AVAILABLE
    : [strategyKindLabel(row.strategy_kind), row.decider].filter(Boolean).join(' · ');

// The values are the API's: the page formats them and sorts them, and computes nothing (ADR 0136). The name comes
// first, the column that stays in view and links the flow (R6.4.4).
const columnsFor = (comparison: Comparison): DataTableColumn<FlowRankingRow>[] => [
  { header: 'Flusso', sortKey: 'name', cell: (row) => row.flow_name },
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

const CompareLink = ({ period, chosen }: { period: Period; chosen: readonly string[] }) => (
  <p className="mt-4">
    <Link
      to={paths.comparison.getHref(chosen, apiSearchOf(period))}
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
  shown: readonly string[];
  choose: ComparedFlowsChoice['choose'];
}) => (
  <div className="mb-2 flex flex-wrap gap-2">
    <CommandButton tone="secondary" onClick={() => choose(shown)}>
      Seleziona tutti
    </CommandButton>
    <CommandButton tone="secondary" onClick={() => choose([])}>
      Deseleziona tutti
    </CommandButton>
  </div>
);

const RankingTable = ({ rows, period }: { rows: FlowRankingRow[]; period: Period }) => {
  const [sort, sortBy] = useRankingSort();
  const { chosen, toggle, choose } = useComparedFlows();
  const sorted = sortRanking(rows, sort);
  return (
    <>
      <p className="mb-2 text-sm text-slate-600">
        Scegli i flussi per confrontarne le equity curve.
      </p>
      <ChoiceCommands shown={sorted.map((row) => row.flow_id)} choose={choose} />
      <DataTable
        label="Classifica dei flussi"
        columns={columnsFor({ chosen, toggle })}
        rows={sorted}
        rowKey={(row) => row.flow_id}
        rowHref={(row) => paths.flow.getHref(row.flow_id)}
        empty="Nessun flusso con cicli nel periodo."
        sort={sort}
        onSort={sortBy}
      />
      {chosen.length > 0 && <CompareLink period={period} chosen={chosen} />}
    </>
  );
};

/** The ranking of the flows over the period chosen on the page, sortable by any column (R2.4.2). */
export const FlowRanking = () => {
  const [period] = usePeriod();
  const ranking = useFlowRanking(period);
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
  return <RankingTable rows={ranking.data} period={period} />;
};

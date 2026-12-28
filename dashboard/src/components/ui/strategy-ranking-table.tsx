import type { StrategyDecision } from '@/types/strategy-decision';
import { formatPercent } from '@/utils/format-amount';

import { ActionLabel } from './action-label';
import { DataTable, type DataTableColumn } from './data-table';

type RankedAsset = StrategyDecision['asset'][number];

const NOTHING = '—';

const columnsOf = (valueLabel: string): readonly DataTableColumn<RankedAsset>[] => [
  { header: 'Asset', cell: (row) => row.asset },
  { header: 'Posto', cell: (row) => (row.posto === null ? NOTHING : String(row.posto)) },
  {
    header: valueLabel,
    cell: (row) => (row.valore === null ? NOTHING : formatPercent(row.valore)),
  },
  { header: 'Categoria', cell: (row) => row.categoria },
  { header: 'Posizione', cell: (row) => row.posizione ?? NOTHING },
  { header: 'Azione', cell: (row) => <ActionLabel value={row.azione} /> },
];

/**
 * The ranking a classic strategy made in a cycle, one row per asset with place, value, category, position held and
 * action decided, the asset first, so it stays in view while the table scrolls (R7.2.5); the reason of every row under
 * it, and the note of a cycle that kept everything above the table (R7.1.1).
 */
export const StrategyRankingTable = ({ decision }: { readonly decision: StrategyDecision }) => {
  const valueLabel = decision.valore.charAt(0).toUpperCase() + decision.valore.slice(1);
  return (
    <div className="space-y-2">
      {decision.nota !== null && <p role="note">{decision.nota}</p>}
      <DataTable
        label={`Classifica di ${decision.strategia}`}
        columns={columnsOf(valueLabel)}
        rows={decision.asset}
        rowKey={(row) => row.asset}
        rowDetail={(row) => row.motivo}
      />
    </div>
  );
};

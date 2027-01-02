import { Link, useSearchParams } from 'react-router';

import { DataTable, type DataTableColumn } from '@/components/ui/data-table';
import { DETAIL_VALUE, DETAILS_GRID } from '@/components/ui/details-list';
import { DirectionLabel } from '@/components/ui/direction-label';
import { ErrorMessage } from '@/components/ui/error-message';
import { Loading } from '@/components/ui/loading';
import { paths } from '@/config/paths';
import { useAccountOfFlow } from '@/hooks/use-account-flows';
import { formatExactNumber, formatMoney, formatPrice } from '@/utils/format-amount';

import { useFlowState, type OpenPosition } from '../api/get-flow-state';

import { PnlAmount, PnlPercent } from './pnl';

const NONE = '—';

const priceOrNone = (price: string | null): string => (price === null ? NONE : formatPrice(price));

const SHARED = 'ml-2 rounded bg-slate-100 px-1.5 py-0.5 text-xs text-slate-600';

// On an asset shared with other flows the row is the quota of this one alone (R1.1.10), and «condiviso» leads to the
// row of the asset in the total of the account (R2.2.9, ADR scheda-totale-nella-pagina-del-conto).
const AssetName = ({
  position,
  accountId,
}: {
  readonly position: OpenPosition;
  readonly accountId: string | null;
}) => (
  <>
    {position.asset}
    {position.shared &&
      (accountId === null ? (
        <span className={SHARED}>condiviso</span>
      ) : (
        <Link
          to={paths.accountTotal.getHref(accountId, position.asset)}
          className={`${SHARED} text-blue-800 underline`}
        >
          condiviso
        </Link>
      ))}
  </>
);

const columnsIn = (currency: string, accountId: string | null): DataTableColumn<OpenPosition>[] => [
  {
    header: 'Asset',
    cell: (position) => <AssetName position={position} accountId={accountId} />,
  },
  { header: 'Direzione', cell: (position) => <DirectionLabel value={position.side} /> },
  { header: 'Dimensione', cell: (position) => formatExactNumber(position.size) },
  { header: 'Leva', cell: (position) => position.leverage },
  { header: 'Prezzo di ingresso', cell: (position) => formatPrice(position.entry_price) },
  { header: 'Obiettivo', cell: (position) => priceOrNone(position.target_price) },
  { header: 'Stop', cell: (position) => priceOrNone(position.stop_price) },
  // Empty when the API gives no value: the dashboard computes nothing (ADR stop-che-segue-il-prezzo-nella-dashboard).
  {
    header: 'Massimo profitto raggiunto',
    cell: ({ max_profit_reached: reached }) =>
      reached === null ? NONE : `${formatMoney(reached)} ${currency}`,
  },
  { header: 'Margine', cell: (position) => `${formatMoney(position.margin)} ${currency}` },
  {
    header: 'PnL',
    cell: (position) => <PnlAmount amount={position.unrealized_pnl} unit={currency} />,
  },
  { header: 'PnL %', cell: (position) => <PnlPercent percent={position.unrealized_pnl_percent} /> },
];

// The condition that invalidates the opening is a text of the agent: it wraps under the position (R3.1.1).
const invalidationOf = ({ invalidation }: OpenPosition) =>
  invalidation === null ? undefined : (
    <dl className={DETAILS_GRID}>
      <dt className="font-medium text-slate-600">Invalidazione</dt>
      <dd className={DETAIL_VALUE}>{invalidation}</dd>
    </dl>
  );

/**
 * The positions the flow holds now, as the exchange shows them through the state of the flow (R2.2.4), with the exit
 * plan in force of each (ADR piano-di-uscita-nella-dashboard).
 */
export const OpenPositions = ({ flowId }: { flowId: string }) => {
  const state = useFlowState(flowId);
  const accountId = useAccountOfFlow(flowId);
  // The link of a notification points at the position by its asset (ADR posizione-evidenziata-dall-indirizzo).
  const [search] = useSearchParams();
  const asset = search.get('asset');
  if (state.isPending) {
    return <Loading />;
  }
  // A failed rereading keeps the data already read on the page: the warning is the page's (ADR 0119).
  if (state.data === undefined) {
    return <ErrorMessage error={state.error} />;
  }
  return (
    <DataTable
      label="Posizioni aperte"
      columns={columnsIn(state.data.currency, accountId)}
      rows={state.data.positions}
      rowKey={(position) => position.asset}
      rowDetail={invalidationOf}
      highlightedRow={(position) => position.asset === asset}
      empty="Nessuna posizione aperta."
    />
  );
};

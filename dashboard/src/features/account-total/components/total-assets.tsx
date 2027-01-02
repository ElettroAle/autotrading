import { useId } from 'react';
import { useSearchParams } from 'react-router';

import { Card } from '@/components/ui/card';
import { DataTable, type DataTableColumn } from '@/components/ui/data-table';
import { DirectionLabel } from '@/components/ui/direction-label';
import { formatExactNumber, formatPrice, formatSignedMoney } from '@/utils/format-amount';
import { gainTone } from '@/utils/gain-tone';

import type { HeldByFlow, TotalAsset } from '../api/get-account-total';

const NONE = '—';

const Result = ({ amount, currency }: { readonly amount: string; readonly currency: string }) => (
  <span className={gainTone(amount)}>
    {formatSignedMoney(amount)} {currency}
  </span>
);

const heldColumnsIn = (currency: string): DataTableColumn<HeldByFlow>[] => [
  { header: 'Flusso', cell: (held) => held.flow_name },
  { header: 'Direzione', cell: (held) => <DirectionLabel value={held.side} /> },
  { header: 'Quantità', cell: (held) => formatExactNumber(held.size) },
  { header: 'Prezzo di ingresso', cell: (held) => formatPrice(held.entry_price) },
  {
    header: 'Stop',
    cell: (held) => (held.stop_price === null ? NONE : formatPrice(held.stop_price)),
  },
  {
    header: 'Risultato',
    cell: (held) => <Result amount={held.unrealized_pnl} currency={currency} />,
  },
];

const columnsIn = (currency: string): DataTableColumn<TotalAsset>[] => [
  { header: 'Asset', cell: (asset) => asset.asset },
  { header: 'Flussi', cell: (asset) => asset.quotas.map((held) => held.flow_name).join(', ') },
  {
    header: 'Direzione',
    cell: (asset) => (asset.side === null ? NONE : <DirectionLabel value={asset.side} />),
  },
  { header: 'Quantità', cell: (asset) => formatExactNumber(asset.size) },
  { header: 'Al rialzo', cell: (asset) => formatExactNumber(asset.long_size) },
  { header: 'Al ribasso', cell: (asset) => formatExactNumber(asset.short_size) },
  {
    header: 'Risultato',
    cell: (asset) => <Result amount={asset.unrealized_pnl} currency={currency} />,
  },
];

/**
 * The positions of the account by asset: what there is in all on it, the exposures apart and their sum, and, opening
 * the row, what each flow holds; the asset of the address stands out, already open (R2.2.9).
 */
export const TotalAssets = ({
  assets,
  currency,
}: {
  readonly assets: readonly TotalAsset[];
  readonly currency: string;
}) => {
  const titleId = useId();
  const [search] = useSearchParams();
  const chosen = search.get('asset');
  return (
    <Card as="section" aria-labelledby={titleId} className="mt-4 min-w-0">
      <h3 id={titleId} className="mb-2 text-lg font-semibold">
        Posizioni per asset
      </h3>
      <DataTable
        label="Posizioni del conto per asset"
        columns={columnsIn(currency)}
        rows={assets}
        rowKey={(asset) => asset.asset}
        highlightedRow={(asset) => asset.asset === chosen}
        highlightText="Asset scelto"
        empty="Nessuna posizione aperta."
        rowDetail={(asset) => (
          <details open={asset.asset === chosen}>
            <summary className="min-h-11 cursor-pointer py-2 font-medium text-blue-800">
              Quote dei flussi su {asset.asset}
            </summary>
            <DataTable
              label={`Quote su ${asset.asset}`}
              columns={heldColumnsIn(currency)}
              rows={asset.quotas}
              rowKey={(held) => held.flow_id}
            />
          </details>
        )}
      />
    </Card>
  );
};

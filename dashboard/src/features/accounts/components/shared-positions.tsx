import { useId } from 'react';

import { Card } from '@/components/ui/card';
import { DataTable, type DataTableColumn } from '@/components/ui/data-table';
import { DirectionLabel } from '@/components/ui/direction-label';
import { paths } from '@/config/paths';
import { formatExactNumber, formatPrice } from '@/utils/format-amount';

import { useSharedAssets, type AccountQuota, type SharedAsset } from '../api/get-account-state';

const columns: DataTableColumn<AccountQuota>[] = [
  { header: 'Flusso', cell: (quota) => quota.flow_name },
  { header: 'Direzione', cell: (quota) => <DirectionLabel value={quota.side} /> },
  { header: 'Dimensione', cell: (quota) => formatExactNumber(quota.size) },
  { header: 'Prezzo di ingresso', cell: (quota) => formatPrice(quota.entry_price) },
  { header: 'Leva', cell: (quota) => quota.leverage },
];

const NetPosition = ({ shared }: { readonly shared: SharedAsset }) =>
  shared.side === null ? (
    <p className="mb-2 text-sm text-slate-600">
      Nessuna posizione complessiva: le quote si annullano
    </p>
  ) : (
    <p className="mb-2 text-sm text-slate-600">
      Posizione complessiva: <DirectionLabel value={shared.side} /> {formatExactNumber(shared.size)}
    </p>
  );

const SharedAssetQuotas = ({ shared }: { readonly shared: SharedAsset }) => (
  <div className="mt-3">
    <h4 className="font-semibold">{shared.asset}</h4>
    <NetPosition shared={shared} />
    <DataTable
      label={`Quote su ${shared.asset}`}
      columns={columns}
      rows={shared.quotas}
      rowKey={(quota) => quota.flow_id}
      rowHref={(quota) => paths.flowPositions.getHref(quota.flow_id, shared.asset)}
    />
  </div>
);

/**
 * The assets the flows of the account share, each with the one position the account holds and the quota of every flow
 * (R1.1.10). Nothing on an account without shared assets. A state the exchange does not give is told by the balance
 * above, so this section waits silently.
 */
export const SharedPositions = ({ accountId }: { readonly accountId: string }) => {
  const titleId = useId();
  const shared = useSharedAssets(accountId).data;
  if (shared === undefined || shared.length === 0) {
    return null;
  }
  return (
    <Card as="section" aria-labelledby={titleId} className="mt-4 min-w-0">
      <h3 id={titleId} className="text-lg font-semibold">
        Asset condivisi fra flussi
      </h3>
      {shared.map((each) => (
        <SharedAssetQuotas key={each.asset} shared={each} />
      ))}
    </Card>
  );
};

import { useId } from 'react';

import { Card } from '@/components/ui/card';
import { DataTable, type DataTableColumn } from '@/components/ui/data-table';
import { formatExactNumber, formatPrice } from '@/utils/format-amount';
import { formatInstant } from '@/utils/format-instant';

import { useFlowState, type WaitingOrder } from '../api/get-flow-state';

const COLUMNS: DataTableColumn<WaitingOrder>[] = [
  { header: 'Asset', cell: (order) => order.asset },
  { header: 'Lato', cell: (order) => order.side },
  { header: 'Tipo', cell: (order) => order.kind },
  { header: 'Prezzo', cell: (order) => formatPrice(order.price) },
  { header: 'Quantità', cell: (order) => formatExactNumber(order.size) },
  { header: 'Quantità eseguita', cell: (order) => formatExactNumber(order.filled_size) },
  { header: 'Scadenza', cell: (order) => formatInstant(order.expires_at) },
];

/**
 * The orders at limit of the flow still waiting on the exchange, from the same reading of the state that gives its open
 * positions: nothing without orders, and nothing while the state is not read, which the positions already tell (R1.5.7,
 * ADR esecuzione-a-limite-nella-dashboard).
 */
export const WaitingOrders = ({ flowId }: { flowId: string }) => {
  const titleId = useId();
  const orders = useFlowState(flowId).data?.waiting_orders ?? [];
  if (orders.length === 0) {
    return null;
  }
  return (
    <Card as="section" aria-labelledby={titleId} className="mt-4">
      <h3 id={titleId} className="text-lg font-semibold">
        Ordini in attesa
      </h3>
      <p className="mb-3 text-sm text-slate-600">
        Gli ordini a limite che aspettano sull&apos;exchange: alla scadenza la parte non eseguita va
        a mercato.
      </p>
      <DataTable
        label="Ordini in attesa"
        columns={COLUMNS}
        rows={orders}
        rowKey={(order) => `${order.asset}/${order.kind}/${order.side}`}
      />
    </Card>
  );
};

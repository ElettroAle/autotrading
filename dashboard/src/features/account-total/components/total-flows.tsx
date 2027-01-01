import { useId } from 'react';

import { Card } from '@/components/ui/card';
import { DataTable, type DataTableColumn } from '@/components/ui/data-table';
import { paths } from '@/config/paths';
import { formatAmount, formatRate, formatSignedAmount } from '@/utils/format-amount';
import { gainTone } from '@/utils/gain-tone';

import type { TotalFlow } from '../api/get-account-total';

const columnsIn = (currency: string): DataTableColumn<TotalFlow>[] => [
  { header: 'Flusso', cell: (flow) => flow.flow_name },
  { header: 'Valore', cell: (flow) => `${formatAmount(flow.value)} ${currency}` },
  {
    header: 'Guadagno nel periodo',
    cell: (flow) => (
      <span className={gainTone(flow.gain)}>
        {formatSignedAmount(flow.gain)} {currency}
      </span>
    ),
  },
  {
    header: 'Peso sul totale',
    cell: (flow) => (flow.weight_percent === null ? '—' : formatRate(flow.weight_percent)),
  },
];

/** The flows of the account, each with its value, its gain and its weight, and the link to its page (R2.2.9). */
export const TotalFlows = ({
  flows,
  currency,
}: {
  readonly flows: readonly TotalFlow[];
  readonly currency: string;
}) => {
  const titleId = useId();
  return (
    <Card as="section" aria-labelledby={titleId} className="mt-4 min-w-0">
      <h3 id={titleId} className="mb-2 text-lg font-semibold">
        Flussi del conto
      </h3>
      <DataTable
        label="Elenco dei flussi del conto"
        columns={columnsIn(currency)}
        rows={flows}
        rowKey={(flow) => flow.flow_id}
        rowHref={(flow) => paths.flow.getHref(flow.flow_id)}
      />
    </Card>
  );
};

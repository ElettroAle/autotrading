import { DataTable, type DataTableColumn } from '@/components/ui/data-table';
import { formatPrice, formatRoundedResult } from '@/utils/format-amount';
import { formatInstant } from '@/utils/format-instant';

import type { TrialPosition } from '../api/trial-schemas';

const COLUMNS: DataTableColumn<TrialPosition>[] = [
  { header: 'Asset', cell: (position) => position.asset },
  { header: 'Direzione', cell: (position) => `${position.side} ${position.leverage}x` },
  { header: 'Apertura', cell: (position) => formatInstant(position.opened_at) },
  { header: 'Prezzo di apertura', cell: (position) => formatPrice(position.open_price) },
  { header: 'Chiusura', cell: (position) => formatInstant(position.closed_at) },
  { header: 'Prezzo di chiusura', cell: (position) => formatPrice(position.close_price) },
  {
    header: 'Risultato netto',
    cell: (position) => `${formatRoundedResult(position.net_pnl)} USDC`,
  },
  { header: 'Motivo', cell: (position) => position.reason },
];

export const TrialPositions = ({ positions }: { readonly positions: readonly TrialPosition[] }) => (
  <DataTable
    label="Posizioni chiuse della prova"
    columns={COLUMNS}
    rows={positions}
    rowKey={(position) => `${position.asset}-${position.opened_at}-${position.closed_at}`}
    empty="Nessuna posizione chiusa."
  />
);

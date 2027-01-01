import { Card } from '@/components/ui/card';
import { DETAIL_VALUE, DETAILS_GRID } from '@/components/ui/details-list';
import { formatAmount, formatPercent, formatSignedAmount } from '@/utils/format-amount';
import { gainTone } from '@/utils/gain-tone';

import type { AccountTotalData } from '../api/get-account-total';

const Figure = ({
  term,
  value,
  tone = '',
}: {
  readonly term: string;
  readonly value: string;
  readonly tone?: string;
}) => (
  <>
    <dt className="font-medium text-slate-600">{term}</dt>
    <dd aria-label={term} className={`${DETAIL_VALUE} ${tone}`}>
      {value}
    </dd>
  </>
);

/** The total of the flows of the account: their value now and what they gained in the period (R2.2.9). */
export const TotalSummary = ({ total }: { readonly total: AccountTotalData }) => (
  <Card as="section" aria-label="Totale del conto" className="min-w-0">
    <dl className={DETAILS_GRID}>
      <Figure term="Valore" value={`${formatAmount(total.value)} ${total.currency}`} />
      <Figure
        term="Guadagno nel periodo"
        value={`${formatSignedAmount(total.gain)} ${total.currency}`}
        tone={gainTone(total.gain)}
      />
      <Figure
        term="Guadagno sul capitale dei flussi"
        value={total.gain_percent === null ? '—' : formatPercent(total.gain_percent)}
        tone={gainTone(total.gain_percent)}
      />
    </dl>
  </Card>
);

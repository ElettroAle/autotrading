import { useParams } from 'react-router';

import { PeriodSelector } from '@/components/ui/period-selector/period-selector';
import { AccountTotal } from '@/features/account-total/components/account-total';

/** The tab Totale of the page of the account: its flows together in the period chosen (R2.2.9). */
export const AccountTotalRoute = () => {
  const { accountId = '' } = useParams();
  return (
    <>
      <PeriodSelector />
      <AccountTotal accountId={accountId} />
    </>
  );
};

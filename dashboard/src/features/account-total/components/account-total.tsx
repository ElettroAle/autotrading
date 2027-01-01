import { ErrorMessage } from '@/components/ui/error-message';
import { Loading } from '@/components/ui/loading';
import { isComplete, usePeriod } from '@/components/ui/period-selector/use-period';

import { useAccountTotal } from '../api/get-account-total';

import { TotalAssets } from './total-assets';
import { TotalChart } from './total-chart';
import { TotalFlows } from './total-flows';
import { TotalSummary } from './total-summary';

/**
 * The flows of the account together in the period of the page: the total, its value in time, the flows and the
 * positions by asset, from the top (R2.2.9, ADR scheda-totale-nella-pagina-del-conto).
 */
export const AccountTotal = ({ accountId }: { readonly accountId: string }) => {
  const [period] = usePeriod();
  const total = useAccountTotal(accountId, period);
  if (!isComplete(period)) {
    return <p className="text-slate-600">Scegli l’inizio e la fine dell’intervallo.</p>;
  }
  if (total.isPending) {
    return <Loading />;
  }
  // A failed rereading keeps the data already read on the page: the warning is the page's (ADR 0119).
  if (total.data === undefined) {
    return <ErrorMessage error={total.error} />;
  }
  return (
    <>
      <TotalSummary total={total.data} />
      <TotalChart total={total.data} />
      <TotalFlows flows={total.data.flows} currency={total.data.currency} />
      <TotalAssets assets={total.data.assets} currency={total.data.currency} />
    </>
  );
};

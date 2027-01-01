import { ViewTabs } from '@/components/ui/view-tabs';
import { paths } from '@/config/paths';
import { useHasTotal } from '@/hooks/use-account-flows';

/**
 * The tabs of the page of the account, each with an address of its own: the overview, the total of its flows when it has
 * two or more, the reconciliation, the history of the capital and the settings (ADR
 * elenco-dei-conti-e-pagina-del-conto, ADR scheda-totale-nella-pagina-del-conto).
 */
export const AccountTabs = ({ accountId }: { readonly accountId: string }) => {
  const hasTotal = useHasTotal(accountId);
  const views = [
    { name: 'Panoramica', to: paths.account.getHref(accountId) },
    { name: 'Totale', to: paths.accountTotal.getHref(accountId) },
    { name: 'Riconciliazione', to: paths.accountReconciliation.getHref(accountId) },
    { name: 'Capitale', to: paths.accountCapital.getHref(accountId) },
    { name: 'Impostazioni', to: paths.accountSettings.getHref(accountId) },
  ];
  return (
    <ViewTabs
      label="Schede del conto"
      views={views.filter((view) => hasTotal || view.name !== 'Totale')}
    />
  );
};

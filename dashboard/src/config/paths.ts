import type { TrialChanges } from '@/types/trial-changes';
import { withComparedFlows, withComparedTrials } from '@/utils/compared-flows';
import { searchOfChanges } from '@/utils/trial-changes';

export const paths = {
  home: {
    path: '/',
    getHref: () => '/',
  },
  login: {
    path: '/login',
    getHref: (returnTo?: string) =>
      returnTo === undefined ? '/login' : `/login?returnTo=${encodeURIComponent(returnTo)}`,
  },
  accounts: {
    path: '/accounts',
    getHref: () => '/accounts',
  },
  // The page of an account, with its tabs as the page of a flow: the overview first (ADR
  // elenco-dei-conti-e-pagina-del-conto).
  account: {
    path: '/accounts/:accountId',
    getHref: (accountId: string) => `/accounts/${encodeURIComponent(accountId)}`,
  },
  // The flows of the account together, the tab Totale; with an asset, its row is the one in sight (R2.2.9).
  accountTotal: {
    path: '/accounts/:accountId/total',
    getHref: (accountId: string, asset?: string) => {
      const search = asset === undefined ? '' : `?${new URLSearchParams({ asset }).toString()}`;
      return `/accounts/${encodeURIComponent(accountId)}/total${search}`;
    },
  },
  accountReconciliation: {
    path: '/accounts/:accountId/reconciliation',
    getHref: (accountId: string) => `/accounts/${encodeURIComponent(accountId)}/reconciliation`,
  },
  // The history of the capital of an account, the tab Capitale of its page (R3.4.2).
  accountCapital: {
    path: '/accounts/:accountId/capital',
    getHref: (accountId: string) => `/accounts/${encodeURIComponent(accountId)}/capital`,
  },
  accountSettings: {
    path: '/accounts/:accountId/settings',
    getHref: (accountId: string) => `/accounts/${encodeURIComponent(accountId)}/settings`,
  },
  // The alarms of an account of before the alerts: the address leads to the alerts of the account (R6.2.3).
  accountAlarms: {
    path: '/accounts/:accountId/alarms',
    getHref: (accountId: string) => `/accounts/${encodeURIComponent(accountId)}/alarms`,
  },
  // Filters ride in the query string, so a filtered list has a link of its own (R6.4.4).
  alerts: {
    path: '/alerts',
    getHref: (filters: Readonly<Record<string, string>> = {}) => {
      const query = new URLSearchParams(filters).toString();
      return query === '' ? '/alerts' : `/alerts?${query}`;
    },
  },
  alert: {
    path: '/alerts/:alertId',
    getHref: (alertId: string) => `/alerts/${encodeURIComponent(alertId)}`,
  },
  newFlow: {
    path: '/flows/new',
    getHref: () => '/flows/new',
  },
  flow: {
    path: '/flows/:flowId',
    getHref: (flowId: string) => `/flows/${encodeURIComponent(flowId)}`,
  },
  editFlow: {
    path: '/flows/:flowId/edit',
    getHref: (flowId: string) => `/flows/${encodeURIComponent(flowId)}/edit`,
  },
  notifications: {
    path: '/notifications',
    getHref: () => '/notifications',
  },
  // Tab and filters ride in the query string, so a search of the history has a link of its own (ADR 0139).
  history: {
    path: '/history',
    getHref: () => '/history',
  },
  // The settings of the platform, not of the user, with the emergency closing of every flow (ADR
  // voce-generale-con-la-zona-pericolosa).
  generalSettings: {
    path: '/settings/general',
    getHref: () => '/settings/general',
  },
  providerKeys: {
    path: '/provider-keys',
    getHref: () => '/provider-keys',
  },
  // The sources of the catalog, each with its trial (ADR pagina-fonti-con-la-prova).
  sources: {
    path: '/fonti',
    getHref: () => '/fonti',
  },
  // The cycles of a flow filtered on an outcome, as the failed cycles of its results lead to them (R6.4.2).
  flowCycles: {
    path: '/flows/:flowId/cycles',
    getHref: (flowId: string, page = 1, outcome = '') => {
      const search = new URLSearchParams();
      if (outcome !== '') {
        search.set('outcome', outcome);
      }
      if (page !== 1) {
        search.set('page', String(page));
      }
      const query = search.toString();
      return `/flows/${encodeURIComponent(flowId)}/cycles${query === '' ? '' : `?${query}`}`;
    },
  },
  flowDecisions: {
    path: '/flows/:flowId/decisions',
    getHref: (flowId: string, page = 1) =>
      `/flows/${encodeURIComponent(flowId)}/decisions${page === 1 ? '' : `?page=${page}`}`,
  },
  flowCapital: {
    path: '/flows/:flowId/capital',
    getHref: (flowId: string) => `/flows/${encodeURIComponent(flowId)}/capital`,
  },
  // The position a notification tells is pointed at by its asset (ADR posizione-evidenziata-dall-indirizzo).
  flowPositions: {
    path: '/flows/:flowId/positions',
    getHref: (flowId: string, asset?: string) =>
      `/flows/${encodeURIComponent(flowId)}/positions${asset === undefined ? '' : `?${new URLSearchParams({ asset }).toString()}`}`,
  },
  // A closing a notification tells is pointed at by its asset and the instant it closed.
  flowClosedPositions: {
    path: '/flows/:flowId/closed-positions',
    getHref: (
      flowId: string,
      page = 1,
      closing?: { readonly asset: string; readonly closedAt: string },
    ) => {
      const search = new URLSearchParams();
      if (closing !== undefined) {
        search.set('asset', closing.asset);
        search.set('closed_at', closing.closedAt);
      }
      if (page !== 1) {
        search.set('page', String(page));
      }
      const query = search.toString();
      return `/flows/${encodeURIComponent(flowId)}/closed-positions${query === '' ? '' : `?${query}`}`;
    },
  },
  // A cycle has a page of its own, so it can be shared as a link (ADR 0129).
  cycle: {
    path: '/flows/:flowId/cycles/:plannedAt',
    getHref: (flowId: string, plannedAt: string) =>
      `/flows/${encodeURIComponent(flowId)}/cycles/${encodeURIComponent(plannedAt)}`,
  },
  // Configuration, versions and the zone of danger of a flow, behind the gear of its page (ADR
  // impostazioni-del-flusso-dall-ingranaggio).
  flowSettings: {
    path: '/flows/:flowId/settings',
    getHref: (flowId: string) => `/flows/${encodeURIComponent(flowId)}/settings`,
  },
  // The old address of the configuration of a flow, which leads to its settings.
  oldFlowVersions: {
    path: '/flows/:flowId/versions',
    getHref: (flowId: string) => `/flows/${encodeURIComponent(flowId)}/versions`,
  },
  ranking: {
    path: '/ranking',
    getHref: () => '/ranking',
  },
  // The compared flows and the period travel in the query string, so the ranking links the comparison (ADR 0136).
  comparison: {
    path: '/comparison',
    getHref: (flowIds: readonly string[], periodSearch = '', trialIds: readonly string[] = []) => {
      const flows = withComparedFlows(new URLSearchParams(periodSearch), flowIds);
      return `/comparison?${withComparedTrials(flows, trialIds).toString()}`;
    },
  },
  // The trials of the flows on the past (R4.2.4, ADR sezione-prove-della-dashboard); the chosen ones of the list ride
  // in the query string.
  trials: {
    path: '/trials',
    getHref: (chosen: readonly string[] = []) =>
      chosen.length === 0
        ? '/trials'
        : `/trials?${withComparedTrials(new URLSearchParams(), chosen).toString()}`,
  },
  newTrial: {
    path: '/trials/new',
    getHref: (flowId?: string, changes: TrialChanges = { parameters: {} }) => {
      const search = searchOfChanges(changes);
      if (flowId !== undefined) {
        search.set('flow', flowId);
      }
      const query = search.toString();
      return query === '' ? '/trials/new' : `/trials/new?${query}`;
    },
  },
  trialComparison: {
    path: '/trials/comparison',
    getHref: (trialIds: readonly string[]) =>
      `/trials/comparison?${withComparedTrials(new URLSearchParams(), trialIds).toString()}`,
  },
  trial: {
    path: '/trials/:trialId',
    getHref: (trialId: string) => `/trials/${encodeURIComponent(trialId)}`,
  },
} as const;

import { fakeClock } from './clock';
import { curveOf, periodAdmits, statisticsOf, windowOf } from './flow-statistics';
import type { FakeFlow } from './platform';
import { trialRankingRowsOf } from './trials';

// A draft has never run and an archived flow is over: neither competes (R2.4.2).
const OUT_OF_RANKING = ['archiviato', 'bozza'];

const maxDrawdownOf = (curve: number[]): string => {
  let peak = 0;
  let deepest = 0;
  for (const equity of curve) {
    peak = Math.max(peak, equity);
    if (peak > 0) {
      deepest = Math.max(deepest, ((peak - equity) / peak) * 100);
    }
  }
  return deepest.toFixed(2);
};

const rowOf = (flow: FakeFlow, curve: number[], search: URLSearchParams, now: number) => {
  const admits = periodAdmits(search, now);
  const statistics = statisticsOf(flow, search, now);
  const pnl = flow.history.closedPositions
    .filter((position) => admits(position.closedAt))
    .reduce((total, position) => total + position.netPnl, 0);
  return {
    flow_id: flow.id,
    flow_name: flow.name,
    return_percent: statistics.return_percent,
    max_drawdown_percent: maxDrawdownOf(curve),
    pnl: String(pnl),
    total_fees: statistics.total_fees,
    win_rate_percent: statistics.win_rate_percent,
    operations: statistics.operations,
    model_cost_usd: statistics.model_cost_usd,
    model_calls_without_cost: statistics.model_calls_without_cost,
    // How the flow decides, as the API reports it (R7.1.1).
    strategy_kind: flow.strategyKind,
    decider: flow.classicStrategy?.name ?? flow.model,
    strategy_preset: flow.classicStrategy?.preset ?? null,
    kind: 'flow',
    trial_id: null,
    trial_since: null,
    trial_until: null,
  };
};

type Row = { readonly flow_name: string; readonly return_percent: string | null };

// From the highest return, the flows without one last, the name breaking a tie, as the API orders them (ADR 0135).
const byReturn = (one: Row, other: Row): number => {
  if (one.return_percent === null || other.return_percent === null) {
    return Number(one.return_percent === null) - Number(other.return_percent === null);
  }
  return (
    Number(other.return_percent) - Number(one.return_percent) ||
    one.flow_name.localeCompare(other.flow_name)
  );
};

/**
 * The ranking of the flows as the API computes it (R2.4.2): the flows neither drafts nor archived with a cycle in the period, the
 * return and the drawdown on their equity, the statistics of the same period; a period it rejects throws.
 */
export const rankingOf = (
  flows: FakeFlow[],
  search: URLSearchParams,
  account: string,
  now = fakeClock.now(),
) => {
  const window = windowOf(search, now);
  const rows = flows
    .filter((flow) => !OUT_OF_RANKING.includes(flow.status))
    .map((flow) => ({ flow, curve: curveOf(flow, window) }))
    .filter(({ curve }) => curve.length > 0)
    .map(({ flow, curve }) => rowOf(flow, curve, search, now));
  // The completed trials only when asked, marked apart (R4.2.4).
  const trials =
    search.get('include_trials') === 'true'
      ? trialRankingRowsOf(account, periodAdmits(search, now))
      : [];
  return [...rows, ...trials].toSorted(byReturn);
};

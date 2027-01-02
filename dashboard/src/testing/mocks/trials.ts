/**
 * The trials of the fake platform, as the API answers them (R4.2.4): what each user asked, and what a completed one
 * left. Only what the tests of the dashboard go through is here.
 */

export type FakeTrialStatus = 'in coda' | 'in esecuzione' | 'conclusa' | 'annullata' | 'fallita';

export type FakeTrialPoint = { readonly at: Date; readonly equity: number; readonly btc: number };

export type FakeTrialRequest = {
  readonly since: string;
  readonly until: string;
  readonly capital?: string;
  readonly slippage_percent?: string;
  readonly classic_strategy?: string;
  readonly preset?: string;
  readonly parameters?: Record<string, string | null>;
  readonly assets?: string[];
};

export type FakeTrial = {
  readonly id: string;
  readonly account: string;
  readonly flowId: string;
  readonly flowName: string;
  readonly request: FakeTrialRequest;
  status: FakeTrialStatus;
  cyclesDone: number;
  readonly cyclesTotal: number;
  failure: string | null;
  readonly equity: readonly FakeTrialPoint[];
};

const DAY = 24 * 60 * 60 * 1000;
const CAPITAL = 1000;

/** A trial of the flow over October, gaining 6% while holding BTC gains 3%, unless the options say otherwise. */
export type FakeTrialOptions = Partial<
  Pick<FakeTrial, 'status' | 'cyclesDone' | 'cyclesTotal' | 'failure' | 'request'>
> & { readonly since?: Date; readonly gain?: number };

const state: { trials: FakeTrial[]; next: number } = { trials: [], next: 1 };

const equityOf = (since: number, gain: number): FakeTrialPoint[] =>
  [0, 1, 2].map((step) => ({
    at: new Date(since + step * DAY),
    equity: CAPITAL * (1 + (gain * step) / 200),
    btc: CAPITAL * (1 + (3 * step) / 200),
  }));

export const fakeTrials = {
  reset(): void {
    state.trials = [];
    state.next = 1;
  },

  add(
    account: string,
    flow: { readonly id: string; readonly name: string },
    options: FakeTrialOptions = {},
  ): FakeTrial {
    const since = (options.since ?? new Date('2026-10-01T00:00:00Z')).getTime();
    const status = options.status ?? 'conclusa';
    const total = options.cyclesTotal ?? 48;
    const trial: FakeTrial = {
      id: `trial-${state.next}`,
      account,
      flowId: flow.id,
      flowName: flow.name,
      request: options.request ?? {
        since: new Date(since).toISOString(),
        until: new Date(since + 2 * DAY).toISOString(),
      },
      status,
      cyclesDone: options.cyclesDone ?? (status === 'conclusa' ? total : 0),
      cyclesTotal: total,
      failure: options.failure ?? null,
      equity: status === 'conclusa' ? equityOf(since, options.gain ?? 6) : [],
    };
    state.next += 1;
    state.trials.push(trial);
    return trial;
  },

  /** The trials of the user, the last asked first. */
  of(account: string): FakeTrial[] {
    return state.trials.filter((trial) => trial.account === account).toReversed();
  },

  find(account: string, id: string): FakeTrial | undefined {
    return state.trials.find((trial) => trial.account === account && trial.id === id);
  },

  remove(id: string): void {
    state.trials = state.trials.filter((trial) => trial.id !== id);
  },
};

const percentOf = (first: number, value: number): string =>
  (((value - first) / first) * 100).toFixed(2);

const returnOf = (trial: FakeTrial): string | null => {
  const first = trial.equity[0];
  const last = trial.equity.at(-1);
  return first === undefined || last === undefined ? null : percentOf(first.equity, last.equity);
};

export const trialAnswerOf = (trial: FakeTrial) => ({
  id: trial.id,
  flow_id: trial.flowId,
  flow_name: trial.flowName,
  status: trial.status,
  since: trial.request.since,
  until: trial.request.until,
  capital: trial.request.capital ?? String(CAPITAL),
  slippage_percent: trial.request.slippage_percent ?? '0.1',
  classic_strategy: trial.request.classic_strategy ?? null,
  parameters: trial.request.parameters ?? {},
  preset: trial.request.preset ?? null,
  assets: trial.request.assets ?? null,
  cycles_done: trial.cyclesDone,
  cycles_total: trial.cyclesTotal,
  failure: trial.failure,
  notes: [],
});

export const listedTrialOf = (trial: FakeTrial) => ({
  ...trialAnswerOf(trial),
  return_percent: returnOf(trial),
  max_drawdown_percent: trial.equity.length === 0 ? null : '0.00',
});

const positionsOf = (trial: FakeTrial) =>
  trial.equity.length === 0
    ? []
    : [
        {
          asset: 'BTC',
          side: 'long',
          leverage: 2,
          opened_at: trial.request.since,
          open_price: '60000',
          closed_at: trial.request.until,
          close_price: '61000',
          net_pnl: '12',
          reason: 'take profit',
        },
      ];

export const trialDetailOf = (trial: FakeTrial, admits: (instant: Date) => boolean) => {
  const shown = trial.equity.filter((point) => admits(point.at));
  const first = trial.equity[0];
  const last = trial.equity.at(-1);
  return {
    trial: trialAnswerOf(trial),
    statistics:
      first === undefined || last === undefined
        ? null
        : {
            return_percent: returnOf(trial),
            max_drawdown_percent: '0.00',
            operations: 1,
            win_rate_percent: '100.00',
            total_fees: '4',
            funding: '-1',
            btc_return_percent: percentOf(first.btc, last.btc),
          },
    equity: shown.map((point) => ({
      at: point.at.toISOString(),
      equity: String(point.equity),
      change_percent: percentOf(shown[0]?.equity ?? point.equity, point.equity),
      btc_value: String(point.btc),
    })),
    positions: positionsOf(trial),
  };
};

export const trialCyclesOf = (trial: FakeTrial) =>
  trial.equity.length === 0
    ? []
    : [
        {
          planned_at: trial.request.since,
          outcome: 'concluso',
          decisions: [
            { asset: 'BTC', action: 'apri', direction: 'long', reasoning: 'posto 1 in classifica' },
          ],
          failure: null,
        },
      ];

/** The rows the ranking adds for the completed trials, on the points within the period (R4.2.4). */
export const trialRankingRowsOf = (account: string, admits: (instant: Date) => boolean) =>
  fakeTrials.of(account).flatMap((trial) => {
    const shown = trial.equity.filter((point) => admits(point.at));
    const first = shown[0];
    const last = shown.at(-1);
    if (first === undefined || last === undefined) {
      return [];
    }
    return [
      {
        flow_id: trial.flowId,
        flow_name: trial.flowName,
        return_percent: percentOf(first.equity, last.equity),
        max_drawdown_percent: '0.00',
        pnl: '12',
        total_fees: '4',
        win_rate_percent: '100.00',
        operations: 1,
        model_cost_usd: '0',
        model_calls_without_cost: 0,
        strategy_kind: null,
        decider: null,
        strategy_preset: null,
        kind: 'trial',
        trial_id: trial.id,
        trial_since: trial.request.since,
        trial_until: trial.request.until,
      },
    ];
  });

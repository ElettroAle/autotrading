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
  readonly model?: string;
  readonly instructions?: string;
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
  /** The model that decides in the trial, null for a classic strategy. */
  readonly model: string | null;
  /** The cutoff of the model known when the trial was asked, null when neither catalog nor user gave it. */
  readonly cutoff: string | null;
  /** The fees the exchange took from the trial, in USDC, as the API writes them. */
  readonly fees: string;
};

const DAY = 24 * 60 * 60 * 1000;
const CAPITAL = 1000;

/** A trial of the flow over October, gaining 6% while holding BTC gains 3%, unless the options say otherwise. */
export type FakeTrialOptions = Partial<
  Pick<
    FakeTrial,
    'status' | 'cyclesDone' | 'cyclesTotal' | 'failure' | 'request' | 'model' | 'cutoff' | 'fees'
  >
> & { readonly since?: Date; readonly gain?: number };

/** What one call of the fake models costs, in USD. */
export const FAKE_CALL_USD = 0.002;

const ITALIAN_DAY = new Intl.DateTimeFormat('it-IT', {
  day: 'numeric',
  month: 'long',
  year: 'numeric',
  timeZone: 'UTC',
});

const dayText = (day: string): string => ITALIAN_DAY.format(new Date(`${day}T00:00:00Z`));

/** What the API says of the cutoff of the model over a period that starts at `since` (R4.2.5). */
export const cutoffNoticeOf = (model: string | null, cutoff: string | null, since: string) => {
  if (model === null) {
    return { potentially_tainted: false, cutoff_warning: null };
  }
  if (cutoff === null) {
    return {
      potentially_tainted: false,
      cutoff_warning: 'cutoff del modello sconosciuto, risultato da prendere con cautela',
    };
  }
  const tainted = since.slice(0, 10) < cutoff;
  return {
    potentially_tainted: tainted,
    cutoff_warning: tainted
      ? `potenzialmente viziata: il periodo inizia prima del cutoff del modello, ${dayText(cutoff)}`
      : null,
  };
};

const state: {
  trials: FakeTrial[];
  next: number;
  catalogCutoffs: Map<string, string>;
  userCutoffs: Map<string, string>;
} = { trials: [], next: 1, catalogCutoffs: new Map(), userCutoffs: new Map() };

// The cutoff a user declared is their own: another user does not see it.
const userKey = (account: string, model: string): string => `${account} ${model}`;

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
    state.catalogCutoffs.clear();
    state.userCutoffs.clear();
  },

  declareInCatalog(model: string, cutoff: string): void {
    state.catalogCutoffs.set(model, cutoff);
  },

  declare(account: string, model: string, cutoff: string | null): void {
    if (cutoff === null) {
      state.userCutoffs.delete(userKey(account, model));
      return;
    }
    state.userCutoffs.set(userKey(account, model), cutoff);
  },

  /** The catalog wins over what the user declared. */
  cutoffOf(account: string, model: string): { cutoff: string | null; origin: string | null } {
    const catalog = state.catalogCutoffs.get(model);
    if (catalog !== undefined) {
      return { cutoff: catalog, origin: 'catalogo' };
    }
    const declared = state.userCutoffs.get(userKey(account, model));
    return declared === undefined
      ? { cutoff: null, origin: null }
      : { cutoff: declared, origin: 'utente' };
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
      model: options.model ?? null,
      cutoff: options.cutoff ?? null,
      fees: options.fees ?? '4',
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
  model: trial.model,
  changed_model: trial.request.model ?? null,
  instructions: trial.request.instructions ?? null,
});

export const listedTrialOf = (trial: FakeTrial) => ({
  ...trialAnswerOf(trial),
  return_percent: returnOf(trial),
  max_drawdown_percent: trial.equity.length === 0 ? null : '0.00',
  ...cutoffNoticeOf(trial.model, trial.cutoff, trial.request.since),
});

// Every simulated cycle calls the model once.
const costOf = (trial: FakeTrial): string =>
  trial.model === null ? '0' : String(Number((trial.cyclesDone * FAKE_CALL_USD).toFixed(6)));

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
            total_fees: trial.fees,
            funding: '-1',
            btc_return_percent: percentOf(first.btc, last.btc),
            model_cost_usd: costOf(trial),
            model_calls_without_cost: 0,
          },
    equity: shown.map((point) => ({
      at: point.at.toISOString(),
      equity: String(point.equity),
      change_percent: percentOf(shown[0]?.equity ?? point.equity, point.equity),
      btc_value: String(point.btc),
    })),
    positions: positionsOf(trial),
    ...cutoffNoticeOf(trial.model, trial.cutoff, trial.request.since),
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
          model_cost_usd: trial.model === null ? null : String(FAKE_CALL_USD),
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
        total_fees: trial.fees,
        win_rate_percent: '100.00',
        operations: 1,
        model_cost_usd: costOf(trial),
        model_calls_without_cost: 0,
        ...cutoffNoticeOf(trial.model, trial.cutoff, trial.request.since),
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

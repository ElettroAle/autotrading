/**
 * Positions as the API answers them: the open ones in the state of a flow (R1.6.1), the closed ones in its history
 * (R1.7.2). Amounts are decimal strings, as the API writes them. Unit tests and scenarios build them here; the fake API
 * serves them, the closed ones from the most recent close and in pages.
 */
export type FakeOpenPosition = {
  readonly asset: string;
  readonly side: string;
  readonly size: string;
  readonly leverage: string;
  readonly entry_price: string;
  readonly margin: string;
  readonly unrealized_pnl: string;
  readonly unrealized_pnl_percent: string | null;
  readonly target_price: string | null;
  readonly stop_price: string | null;
  readonly invalidation: string | null;
  readonly max_profit_reached: string | null;
  readonly shared: boolean;
};

/** The quota of a flow on an asset its account shares, as the state of the account lists it (R1.1.10). */
export type FakeAccountQuota = {
  readonly flow_id: string;
  readonly flow_name: string;
  readonly side: string;
  readonly size: string;
  readonly entry_price: string;
  readonly leverage: number;
};

/** A shared asset of an account: without a side when the quotas cancel each other out. */
export type FakeSharedAsset = {
  readonly asset: string;
  readonly side: string | null;
  readonly size: string;
  readonly quotas: readonly FakeAccountQuota[];
};

/** An order at limit of a flow still waiting on the exchange, as the state of the flow lists it (R1.5.6). */
export type FakeWaitingOrder = {
  readonly asset: string;
  readonly side: string;
  readonly kind: string;
  readonly price: string;
  readonly size: string;
  readonly filled_size: string;
  readonly expires_at: string;
};

export type FakeClosedPosition = {
  readonly asset: string;
  readonly side: string;
  readonly leverage: number;
  readonly margin: string;
  readonly open_price: string;
  readonly close_price: string;
  readonly opened_at: string;
  readonly closed_at: string;
  readonly duration_seconds: number;
  readonly pnl: string;
  readonly pnl_percent_of_margin: string;
  readonly fees: string;
  readonly reason: string;
  readonly opening_cycle: string | null;
  readonly closing_cycle: string | null;
};

const HOUR = 3_600_000;

// The API measures the PnL on the margin, and has no percent without margin (ADR 0128).
const percentOf = (pnl: string, margin: string): string | null =>
  Number(margin) === 0 ? null : String((Number(pnl) / Number(margin)) * 100);

export const anOpenPosition = ({
  asset = 'BTC',
  side = 'long',
  size = '0.01',
  leverage = '3',
  entryPrice = '60000',
  margin = '200',
  pnl = '12',
  target = null,
  stop = null,
  invalidation = null,
  maxProfit = null,
  shared = false,
}: {
  asset?: string;
  side?: string;
  size?: string;
  leverage?: string;
  entryPrice?: string;
  margin?: string;
  pnl?: string;
  target?: string | null;
  stop?: string | null;
  invalidation?: string | null;
  maxProfit?: string | null;
  shared?: boolean;
} = {}): FakeOpenPosition => ({
  asset,
  side,
  size,
  leverage,
  entry_price: entryPrice,
  margin,
  unrealized_pnl: pnl,
  unrealized_pnl_percent: percentOf(pnl, margin),
  target_price: target,
  stop_price: stop,
  invalidation,
  max_profit_reached: maxProfit,
  shared,
});

export const aWaitingOrder = ({
  asset = 'BTC',
  side = 'acquisto',
  kind = 'apertura',
  price = '90000',
  size = '0.002',
  filledSize = '0',
  expiresAt = '2026-11-12T14:00:00Z',
}: {
  asset?: string;
  side?: string;
  kind?: string;
  price?: string;
  size?: string;
  filledSize?: string;
  expiresAt?: string;
} = {}): FakeWaitingOrder => ({
  asset,
  side,
  kind,
  price,
  size,
  filled_size: filledSize,
  expires_at: expiresAt,
});

export const aClosedPosition = ({
  closedAt,
  asset = 'BTC',
  side = 'long',
  openPrice = '60000',
  closePrice = '60600',
  margin = '100',
  pnl = '1',
  fees = '0.08',
  reason = "decisione dell'agente",
}: {
  closedAt: Date;
  asset?: string;
  side?: string;
  openPrice?: string;
  closePrice?: string;
  margin?: string;
  pnl?: string;
  fees?: string;
  reason?: string;
}): FakeClosedPosition => ({
  asset,
  side,
  leverage: 1,
  margin,
  open_price: openPrice,
  close_price: closePrice,
  opened_at: new Date(closedAt.getTime() - HOUR).toISOString(),
  closed_at: closedAt.toISOString(),
  duration_seconds: HOUR / 1000,
  pnl,
  pnl_percent_of_margin: percentOf(pnl, margin) ?? '0',
  fees,
  reason,
  opening_cycle: null,
  closing_cycle: null,
});

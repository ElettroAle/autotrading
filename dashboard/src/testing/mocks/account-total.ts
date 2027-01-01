import { fakeClock } from './clock';
import { contains, windowOf } from './flow-statistics';
import { fakePlatform, type FakeAccount, type FakeFlow, type FakeUser } from './platform';
import type { FakeOpenPosition } from './positions';

// Neither a draft nor an archived flow is part of the total of its account (R2.2.9).
const OUT_OF_THE_TOTAL = ['bozza', 'archiviato'];

// The API writes amounts without trailing zeros (ADR 0018); the fake rounds away the noise of binary numbers first.
const amountText = (amount: number): string => String(Number(amount.toFixed(8)));

const percentText = (amount: number, whole: number): string | null =>
  whole <= 0 ? null : ((amount / whole) * 100).toFixed(2);

const sum = (values: readonly number[]): number =>
  values.reduce((total, value) => total + value, 0);

type Point = { readonly instant: number; readonly value: number };

type Share = { readonly flow: FakeFlow; readonly curve: readonly Point[]; readonly gain: number };

// The values of the period from the oldest, closed on the value now when the period reaches it, as the API reads them.
const shareOf = (flow: FakeFlow, search: URLSearchParams, now: number): Share => {
  const window = windowOf(search, now);
  const recorded = flow.equity
    .filter((point) => contains(window, point.plannedAt))
    .map((point) => ({ instant: point.plannedAt.getTime(), value: point.equity }))
    .toSorted((first, second) => first.instant - second.instant);
  const reaches = window.until === undefined || window.until > now;
  const curve =
    recorded.length > 0 && reaches
      ? [...recorded, { instant: now, value: flow.currentCapital }]
      : recorded;
  return { flow, curve, gain: (curve.at(-1)?.value ?? 0) - (curve[0]?.value ?? 0) };
};

const valueAt = (curve: readonly Point[], instant: number): number =>
  (curve.findLast((point) => point.instant <= instant) ?? curve[0])?.value ?? 0;

const totalLine = (shares: readonly Share[]): Point[] => {
  const instants = [...new Set(shares.flatMap((share) => share.curve.map((p) => p.instant)))];
  return instants
    .toSorted((first, second) => first - second)
    .map((instant) => ({
      instant,
      value: sum(
        shares.map((share) =>
          share.curve.length === 0 ? share.flow.currentCapital : valueAt(share.curve, instant),
        ),
      ),
    }));
};

const pointsOf = (points: readonly Point[]) =>
  points.map((point) => ({
    instant: new Date(point.instant).toISOString(),
    value: amountText(point.value),
  }));

type Held = { readonly flow: FakeFlow; readonly position: FakeOpenPosition };

const signed = ({ position }: Held): number =>
  (position.side === 'long' ? 1 : -1) * Number(position.size);

const sideOf = (net: number): string | null => (net === 0 ? null : net > 0 ? 'long' : 'short');

const sizeOn = (held: readonly Held[], side: string): number =>
  sum(held.filter((each) => each.position.side === side).map((each) => Number(each.position.size)));

const assetOf = (asset: string, held: readonly Held[]) => {
  const net = sum(held.map(signed));
  return {
    asset,
    side: sideOf(net),
    size: amountText(Math.abs(net)),
    long_size: amountText(sizeOn(held, 'long')),
    short_size: amountText(sizeOn(held, 'short')),
    unrealized_pnl: amountText(sum(held.map((each) => Number(each.position.unrealized_pnl)))),
    quotas: held.map(({ flow, position }) => ({
      flow_id: flow.id,
      flow_name: flow.name,
      side: position.side,
      size: position.size,
      entry_price: position.entry_price,
      stop_price: position.stop_price,
      unrealized_pnl: position.unrealized_pnl,
    })),
  };
};

const assetsOf = (flows: readonly FakeFlow[]) => {
  const held = flows.flatMap((flow) =>
    fakePlatform.openPositionsOf(flow.id).map((position) => ({ flow, position })),
  );
  const assets = [...new Set(held.map((each) => each.position.asset))].toSorted();
  return assets.map((asset) =>
    assetOf(
      asset,
      held.filter((each) => each.position.asset === asset),
    ),
  );
};

/** The flows of the account together in the period of the request, as the API answers them (R2.2.9). */
export const accountTotalOf = (
  user: FakeUser,
  account: FakeAccount,
  search: URLSearchParams,
  now = fakeClock.now(),
) => {
  const flows = user.flows
    .filter((flow) => flow.accountId === account.id && !OUT_OF_THE_TOTAL.includes(flow.status))
    .toSorted((first, second) => first.name.localeCompare(second.name));
  const shares = flows.map((flow) => shareOf(flow, search, now));
  const value = sum(flows.map((flow) => flow.currentCapital));
  const gain = sum(shares.map((share) => share.gain));
  const capital = sum(flows.map((flow) => flow.allocatedCapital ?? 0));
  return {
    currency: account.currency,
    value: amountText(value),
    gain: amountText(gain),
    gain_percent: percentText(gain, capital),
    points: shares.some((share) => share.curve.length > 0) ? pointsOf(totalLine(shares)) : [],
    flows: shares.map((share) => ({
      flow_id: share.flow.id,
      flow_name: share.flow.name,
      value: amountText(share.flow.currentCapital),
      gain: amountText(share.gain),
      weight_percent: percentText(share.flow.currentCapital, value),
      points: pointsOf(share.curve),
    })),
    assets: assetsOf(flows),
  };
};

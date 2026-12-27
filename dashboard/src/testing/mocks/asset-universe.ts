import type { FakeAssetUniverse, FakeFlow } from './platform';

/** The parameters of the universe as a request of the API sends them (R7.2.4). */
export type AssetUniverseRequest = {
  active?: unknown;
  size?: unknown;
  volume_days?: unknown;
  minimum_age_days?: unknown;
};

/** A parameter outside its values, with the reason and the setting the API names (R7.2.4). */
export class UniverseRefusal extends Error {
  readonly setting: string;

  constructor(message: string, setting: string) {
    super(message);
    this.setting = setting;
  }
}

type Range = {
  readonly setting: string;
  readonly fewest: number;
  readonly most: number;
  readonly reason: string;
};

const SIZE: Range = {
  setting: 'asset_universe.size',
  fewest: 1,
  most: 100,
  reason: 'numero di asset da 1 a 100',
};
const VOLUME_DAYS: Range = {
  setting: 'asset_universe.volume_days',
  fewest: 7,
  most: 90,
  reason: 'giorni di volume da 7 a 90',
};
const MINIMUM_AGE: Range = {
  setting: 'asset_universe.minimum_age_days',
  fewest: 0,
  most: 365,
  reason: 'età minima da 0 a 365 giorni',
};

export const DEFAULT_ASSET_UNIVERSE: FakeAssetUniverse = {
  size: 34,
  volume_days: 30,
  minimum_age_days: 90,
};

const given = (value: unknown): boolean => value !== undefined && value !== null && value !== '';

const withinRange = (value: unknown, current: number, range: Range): number => {
  if (!given(value)) {
    return current;
  }
  const number = Number(value);
  if (!Number.isInteger(number) || number < range.fewest || number > range.most) {
    throw new UniverseRefusal(range.reason, range.setting);
  }
  return number;
};

/**
 * The universe a request leaves to the flow, as the API reads it: nothing sent keeps the one in force, `active` false
 * goes back to the list, a parameter sent turns it on with the others in force or at their default.
 */
export const assetUniverseOf = (
  requested: AssetUniverseRequest | undefined,
  current: FakeAssetUniverse | null,
): FakeAssetUniverse | null => {
  if (requested === undefined || requested.active === false) {
    return requested === undefined ? current : null;
  }
  const parameters = [requested.size, requested.volume_days, requested.minimum_age_days];
  if (requested.active !== true && !parameters.some(given)) {
    return current;
  }
  return universeParametersOf(requested, current ?? DEFAULT_ASSET_UNIVERSE);
};

/** The parameters sent over those of the base, each checked against its values. */
export const universeParametersOf = (
  requested: AssetUniverseRequest,
  base: FakeAssetUniverse = DEFAULT_ASSET_UNIVERSE,
): FakeAssetUniverse => ({
  size: withinRange(requested.size, base.size, SIZE),
  volume_days: withinRange(requested.volume_days, base.volume_days, VOLUME_DAYS),
  minimum_age_days: withinRange(requested.minimum_age_days, base.minimum_age_days, MINIMUM_AGE),
});

/** An asset of the market of the fake exchange: its value traded each day and the days it has been quoted for. */
type FakeMarketAsset = {
  readonly asset: string;
  readonly dailyVolume: number;
  readonly ageDays: number;
};

const MARKET_ASSETS = 60;
const TOP_DAILY_VOLUME = 1_000_000;
const DAILY_STEP = 10_000;
const LISTED_DAYS = 366;

// The assets of the fake exchange from the largest volume down, every one quoted for a year.
const FAKE_MARKET: readonly FakeMarketAsset[] = Array.from(
  { length: MARKET_ASSETS },
  (_, index) => ({
    asset: `A${String(index + 1).padStart(2, '0')}`,
    dailyVolume: TOP_DAILY_VOLUME - index * DAILY_STEP,
    ageDays: LISTED_DAYS,
  }),
);

/** An asset of the list of today, as the API answers it. */
export type FakeUniverseEntry = {
  readonly rank: number;
  readonly asset: string;
  readonly volume: string;
  readonly age_days: number;
};

/** The list of today of the parameters on an account, without the assets of its other flows (R1.1.2, R7.2.4). */
export const universeEntriesOf = (
  universe: FakeAssetUniverse,
  othersOnAccount: readonly FakeFlow[],
): FakeUniverseEntry[] => {
  const taken = new Set(othersOnAccount.flatMap((flow) => flow.assets));
  return FAKE_MARKET.filter((asset) => asset.ageDays >= universe.minimum_age_days)
    .filter((asset) => !taken.has(asset.asset))
    .slice(0, universe.size)
    .map((asset, index) => ({
      rank: index + 1,
      asset: asset.asset,
      volume: String(asset.dailyVolume * Math.min(universe.volume_days, asset.ageDays)),
      age_days: Math.min(asset.ageDays, LISTED_DAYS),
    }));
};

/** The universe of a flow as the API answers it; null for a flow with the list. */
export const flowUniverseOf = (flow: FakeFlow) => {
  if (flow.assetUniverse === null) {
    return null;
  }
  const update = flow.universeUpdate;
  return {
    parameters: flow.assetUniverse,
    updated_at: update?.updated_at ?? null,
    next_update: update?.next_update ?? null,
    assets: update?.assets ?? [],
    entered: update?.entered ?? [],
    exited: update?.exited ?? [],
  };
};

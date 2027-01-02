import type { StrategyChoice, TrialChanges } from '@/types/trial-changes';

const STRATEGY = 'strategy';
const PRESET = 'preset';
const ASSET = 'asset';
// A parameter travels under its own name, so a parameter never collides with the rest of the address.
const PARAMETER = 'p.';

const normalized = (text: string): string => text.trim().replace(',', '.');

const sameAssets = (first: readonly string[], second: readonly string[]): boolean =>
  first.length === second.length && first.every((asset) => second.includes(asset));

const changedParameters = (
  saved: StrategyChoice,
  chosen: StrategyChoice,
): Record<string, string> => {
  // Another strategy or preset starts from its own values, so every value of the form goes.
  const restarted = saved.strategy !== chosen.strategy || saved.preset !== chosen.preset;
  return Object.fromEntries(
    Object.entries(chosen.parameters).filter(
      ([key, value]) => restarted || normalized(value) !== normalized(saved.parameters[key] ?? ''),
    ),
  );
};

/** What the chosen strategy changes of the saved one: nothing for what is the same. */
export const changesBetween = (saved: StrategyChoice, chosen: StrategyChoice): TrialChanges => ({
  ...(chosen.strategy === saved.strategy ? {} : { strategy: chosen.strategy }),
  ...(chosen.preset === saved.preset || chosen.preset === '' ? {} : { preset: chosen.preset }),
  parameters: changedParameters(saved, chosen),
  ...(chosen.assets.length === 0 || sameAssets(saved.assets, chosen.assets)
    ? {}
    : { assets: chosen.assets }),
});

export const hasChanges = ({ strategy, preset, parameters, assets }: TrialChanges): boolean =>
  strategy !== undefined ||
  preset !== undefined ||
  assets !== undefined ||
  Object.keys(parameters).length > 0;

/** The changes in the query string of the new trial, so the page keeps them across a reload. */
export const searchOfChanges = (changes: TrialChanges): URLSearchParams => {
  const search = new URLSearchParams();
  if (changes.strategy !== undefined) {
    search.set(STRATEGY, changes.strategy);
  }
  if (changes.preset !== undefined) {
    search.set(PRESET, changes.preset);
  }
  Object.entries(changes.parameters).forEach(([key, value]) =>
    search.set(`${PARAMETER}${key}`, value),
  );
  changes.assets?.forEach((asset) => search.append(ASSET, asset));
  return search;
};

export const changesInSearch = (search: URLSearchParams): TrialChanges => {
  const strategy = search.get(STRATEGY);
  const preset = search.get(PRESET);
  const assets = search.getAll(ASSET);
  return {
    ...(strategy === null ? {} : { strategy }),
    ...(preset === null ? {} : { preset }),
    parameters: Object.fromEntries(
      [...search].flatMap(([name, value]) =>
        name.startsWith(PARAMETER) ? [[name.slice(PARAMETER.length), value]] : [],
      ),
    ),
    ...(assets.length === 0 ? {} : { assets }),
  };
};

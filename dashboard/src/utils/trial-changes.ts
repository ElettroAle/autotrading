import type { StrategyChoice, TrialChanges } from '@/types/trial-changes';
import { decimalOf } from '@/utils/decimal-text';

const STRATEGY = 'strategy';
const PRESET = 'preset';
const ASSET = 'asset';
const MODEL = 'model';
const INSTRUCTIONS = 'instructions';
// A parameter travels under its own name, so a parameter never collides with the rest of the address.
const PARAMETER = 'p.';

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
      ([key, value]) => restarted || decimalOf(value) !== decimalOf(saved.parameters[key] ?? ''),
    ),
  );
};

/** The parameters as a form holds them: one left empty is a blank text. */
export const textsOf = (
  parameters: Readonly<Record<string, string | null>>,
): Record<string, string> =>
  Object.fromEntries(Object.entries(parameters).map(([key, value]) => [key, value ?? '']));

/** The strategy of the saved version of a flow; on the automatic universe it has no list of assets (R7.2.4). */
export const savedChoiceOf = (flow: {
  readonly classic_strategy: {
    readonly strategy: string;
    readonly preset: string | null;
    readonly parameters: Readonly<Record<string, string | null>>;
  } | null;
  readonly assets: readonly string[];
  readonly asset_universe: object | null;
  readonly model: { readonly name: string } | null;
  readonly instructions: string;
}): StrategyChoice => ({
  strategy: flow.classic_strategy?.strategy ?? '',
  preset: flow.classic_strategy?.preset ?? '',
  parameters: textsOf(flow.classic_strategy?.parameters ?? {}),
  assets: flow.asset_universe === null ? flow.assets : [],
  // A classic flow has no model.
  model: flow.classic_strategy === null ? (flow.model?.name ?? '') : '',
  instructions: flow.instructions,
});

/** What a trial asked of the API changed of the saved version: what is tried again starts from it. */
export const changesOfTrial = (trial: {
  readonly classic_strategy: string | null;
  readonly preset: string | null;
  readonly parameters: Readonly<Record<string, string | null>>;
  readonly assets: readonly string[] | null;
  readonly changed_model: string | null;
  readonly instructions: string | null;
}): TrialChanges => ({
  ...(trial.classic_strategy === null ? {} : { strategy: trial.classic_strategy }),
  ...(trial.preset === null ? {} : { preset: trial.preset }),
  parameters: textsOf(trial.parameters),
  ...(trial.assets === null ? {} : { assets: trial.assets }),
  ...(trial.changed_model === null ? {} : { model: trial.changed_model }),
  ...(trial.instructions === null ? {} : { instructions: trial.instructions }),
});

/** What the chosen strategy changes of the saved one: nothing for what is the same. */
export const changesBetween = (saved: StrategyChoice, chosen: StrategyChoice): TrialChanges => ({
  ...(chosen.strategy === saved.strategy ? {} : { strategy: chosen.strategy }),
  ...(chosen.preset === saved.preset || chosen.preset === '' ? {} : { preset: chosen.preset }),
  parameters: changedParameters(saved, chosen),
  ...(chosen.assets.length === 0 || sameAssets(saved.assets, chosen.assets)
    ? {}
    : { assets: chosen.assets }),
  ...(chosen.model === saved.model || chosen.model === '' ? {} : { model: chosen.model }),
  ...(chosen.instructions === saved.instructions ? {} : { instructions: chosen.instructions }),
});

export const hasChanges = ({ parameters, ...changes }: TrialChanges): boolean =>
  Object.values(changes).some((change) => change !== undefined) ||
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
  if (changes.model !== undefined) {
    search.set(MODEL, changes.model);
  }
  if (changes.instructions !== undefined) {
    search.set(INSTRUCTIONS, changes.instructions);
  }
  return search;
};

export const changesInSearch = (search: URLSearchParams): TrialChanges => {
  const strategy = search.get(STRATEGY);
  const preset = search.get(PRESET);
  const assets = search.getAll(ASSET);
  const model = search.get(MODEL);
  const instructions = search.get(INSTRUCTIONS);
  return {
    ...(strategy === null ? {} : { strategy }),
    ...(preset === null ? {} : { preset }),
    parameters: Object.fromEntries(
      [...search].flatMap(([name, value]) =>
        name.startsWith(PARAMETER) ? [[name.slice(PARAMETER.length), value]] : [],
      ),
    ),
    ...(assets.length === 0 ? {} : { assets }),
    ...(model === null ? {} : { model }),
    ...(instructions === null ? {} : { instructions }),
  };
};

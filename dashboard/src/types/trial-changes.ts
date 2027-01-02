/** What a trial changes of the saved version of a flow, only for the trial (R4.2.1); the parameters as text. */
export type TrialChanges = {
  readonly strategy?: string;
  readonly preset?: string;
  readonly parameters: Readonly<Record<string, string>>;
  readonly assets?: readonly string[];
};

/** The strategy a form shows: what the changes of a trial are counted between. */
export type StrategyChoice = {
  readonly strategy: string;
  /** Empty without a preset. */
  readonly preset: string;
  readonly parameters: Readonly<Record<string, string>>;
  readonly assets: readonly string[];
};

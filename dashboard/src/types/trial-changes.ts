/** What a trial changes of the saved version of a flow, only for the trial (R4.2.1); the parameters as text. */
export type TrialChanges = {
  readonly strategy?: string;
  readonly preset?: string;
  readonly parameters: Readonly<Record<string, string>>;
  readonly assets?: readonly string[];
  /** Only for a flow that decides with the agent, like the instructions. */
  readonly model?: string;
  readonly instructions?: string;
};

/** The strategy a form shows: what the changes of a trial are counted between. */
export type StrategyChoice = {
  readonly strategy: string;
  /** Empty without a preset. */
  readonly preset: string;
  readonly parameters: Readonly<Record<string, string>>;
  readonly assets: readonly string[];
  /** Empty for a classic strategy, which has no model. */
  readonly model: string;
  readonly instructions: string;
};

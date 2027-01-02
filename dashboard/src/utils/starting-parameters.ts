/** The values of the parameters a strategy starts from: those of the preset chosen, or its defaults. */
export const startingParametersOf = (
  strategy: {
    readonly parameters: readonly { readonly key: string; readonly default: string | null }[];
    readonly presets: readonly {
      readonly name: string;
      readonly parameters: Readonly<Record<string, string | null>>;
    }[];
  },
  preset: string,
): Record<string, string> => {
  const chosen = strategy.presets.find((candidate) => candidate.name === preset);
  return Object.fromEntries(
    strategy.parameters.map((parameter) => [
      parameter.key,
      (chosen === undefined ? parameter.default : chosen.parameters[parameter.key]) ?? '',
    ]),
  );
};

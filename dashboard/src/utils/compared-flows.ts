/** One parameter per compared flow, the same in the ranking and in the comparison (ADR 0136, ADR 0137). */
const COMPARED_FLOW = 'flow';

/** The compared flows of a query string, as many as they are, each once (ADR confronto-senza-limite-di-flussi). */
export const comparedFlowsIn = (search: URLSearchParams): string[] => [
  ...new Set(search.getAll(COMPARED_FLOW).filter((flowId) => flowId !== '')),
];

/** The query string with these compared flows in place of the previous ones, the other parameters untouched. */
export const withComparedFlows = (
  current: URLSearchParams,
  flowIds: readonly string[],
): URLSearchParams => {
  const next = new URLSearchParams(current);
  next.delete(COMPARED_FLOW);
  flowIds.forEach((flowId) => next.append(COMPARED_FLOW, flowId));
  return next;
};

/** The completed trials compared beside the flows, one parameter each (R4.2.4). */
const COMPARED_TRIAL = 'trial';

export const comparedTrialsIn = (search: URLSearchParams): string[] => [
  ...new Set(search.getAll(COMPARED_TRIAL).filter((trialId) => trialId !== '')),
];

export const withComparedTrials = (
  current: URLSearchParams,
  trialIds: readonly string[],
): URLSearchParams => {
  const next = new URLSearchParams(current);
  next.delete(COMPARED_TRIAL);
  trialIds.forEach((trialId) => next.append(COMPARED_TRIAL, trialId));
  return next;
};

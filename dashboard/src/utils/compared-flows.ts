/** One parameter per compared flow, the same in the ranking and in the comparison (ADR 0136, ADR 0137). */
const COMPARED_FLOW = 'flow';
/** The completed trials compared beside the flows, one parameter each (R4.2.4). */
const COMPARED_TRIAL = 'trial';

const idsIn = (search: URLSearchParams, name: string): string[] => [
  ...new Set(search.getAll(name).filter((id) => id !== '')),
];

const withIds = (
  current: URLSearchParams,
  name: string,
  ids: readonly string[],
): URLSearchParams => {
  const next = new URLSearchParams(current);
  next.delete(name);
  ids.forEach((id) => next.append(name, id));
  return next;
};

/** The compared flows of a query string, as many as they are, each once (ADR confronto-senza-limite-di-flussi). */
export const comparedFlowsIn = (search: URLSearchParams): string[] => idsIn(search, COMPARED_FLOW);

/** The query string with these compared flows in place of the previous ones, the other parameters untouched. */
export const withComparedFlows = (
  current: URLSearchParams,
  flowIds: readonly string[],
): URLSearchParams => withIds(current, COMPARED_FLOW, flowIds);

export const comparedTrialsIn = (search: URLSearchParams): string[] =>
  idsIn(search, COMPARED_TRIAL);

export const withComparedTrials = (
  current: URLSearchParams,
  trialIds: readonly string[],
): URLSearchParams => withIds(current, COMPARED_TRIAL, trialIds);

// An id already chosen is left out again; any other one joins.
const toggled = (ids: readonly string[], id: string): string[] =>
  ids.includes(id) ? ids.filter((each) => each !== id) : [...ids, id];

export const withToggledFlow = (current: URLSearchParams, flowId: string): URLSearchParams =>
  withComparedFlows(current, toggled(comparedFlowsIn(current), flowId));

export const withToggledTrial = (current: URLSearchParams, trialId: string): URLSearchParams =>
  withComparedTrials(current, toggled(comparedTrialsIn(current), trialId));

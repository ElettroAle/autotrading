import { useCallback } from 'react';
import { useSearchParams } from 'react-router';

import { useSearchChange } from '@/hooks/use-search-change';
import {
  comparedFlowsIn,
  comparedTrialsIn,
  withComparedFlows,
  withComparedTrials,
} from '@/utils/compared-flows';

// A flow chosen is left out again; any other one joins.
const toggled = (flowIds: readonly string[], flowId: string): string[] =>
  flowIds.includes(flowId) ? flowIds.filter((id) => id !== flowId) : [...flowIds, flowId];

export type ComparedFlowsChoice = {
  readonly chosen: readonly string[];
  readonly toggle: (flowId: string) => void;
  /** Replaces the whole choice, with none too (ADR seleziona-tutti-nella-classifica). */
  readonly choose: (flowIds: readonly string[], trialIds?: readonly string[]) => void;
  /** The completed trials chosen beside the flows (R4.2.4). */
  readonly chosenTrials: readonly string[];
  readonly toggleTrial: (trialId: string) => void;
};

/**
 * The flows chosen for the overlaid curves live in the query string, in the same form as in the comparison view, so
 * the ranking hands them over together with the period (ADR 0136). Choices in quick succession add up (ADR 0166).
 */
export const useComparedFlows = (): ComparedFlowsChoice => {
  const [search] = useSearchParams();
  const changeSearch = useSearchChange();
  const toggle = useCallback(
    (flowId: string) => {
      changeSearch((current) =>
        withComparedFlows(current, toggled(comparedFlowsIn(current), flowId)),
      );
    },
    [changeSearch],
  );
  const toggleTrial = useCallback(
    (trialId: string) => {
      changeSearch((current) =>
        withComparedTrials(current, toggled(comparedTrialsIn(current), trialId)),
      );
    },
    [changeSearch],
  );
  const choose = useCallback(
    (flowIds: readonly string[], trialIds: readonly string[] = []) => {
      changeSearch((current) => withComparedTrials(withComparedFlows(current, flowIds), trialIds));
    },
    [changeSearch],
  );
  return {
    chosen: comparedFlowsIn(search),
    toggle,
    choose,
    chosenTrials: comparedTrialsIn(search),
    toggleTrial,
  };
};

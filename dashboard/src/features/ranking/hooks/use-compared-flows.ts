import { useCallback } from 'react';
import { useSearchParams } from 'react-router';

import { useComparedTrials } from '@/hooks/use-compared-trials';
import { useSearchChange } from '@/hooks/use-search-change';
import {
  comparedFlowsIn,
  withComparedFlows,
  withComparedTrials,
  withToggledFlow,
} from '@/utils/compared-flows';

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
  const trials = useComparedTrials();
  const toggle = useCallback(
    (flowId: string) => {
      changeSearch((current) => withToggledFlow(current, flowId));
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
    chosenTrials: trials.chosen,
    toggleTrial: trials.toggle,
  };
};

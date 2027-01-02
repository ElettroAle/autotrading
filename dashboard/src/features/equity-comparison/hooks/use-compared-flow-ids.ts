import { useSearchParams } from 'react-router';

import { useSearchChange } from '@/hooks/use-search-change';
import { comparedFlowsIn, comparedTrialsIn, withComparedTrials } from '@/utils/compared-flows';

/** The flows to compare, from the query string of the page (ADR 0136), each once. */
export const useComparedFlowIds = (): string[] => {
  const [search] = useSearchParams();
  return comparedFlowsIn(search);
};

/** The completed trials compared beside the flows, with the command that adds or removes one (R4.2.4). */
export const useComparedTrials = () => {
  const [search] = useSearchParams();
  const changeSearch = useSearchChange();
  const toggle = (trialId: string) =>
    changeSearch((current) => {
      const chosen = comparedTrialsIn(current);
      return withComparedTrials(
        current,
        chosen.includes(trialId) ? chosen.filter((id) => id !== trialId) : [...chosen, trialId],
      );
    });
  return { chosen: comparedTrialsIn(search), toggle };
};

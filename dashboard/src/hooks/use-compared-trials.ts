import { useCallback } from 'react';
import { useSearchParams } from 'react-router';

import { useSearchChange } from '@/hooks/use-search-change';
import { comparedTrialsIn, withToggledTrial } from '@/utils/compared-flows';

/** The completed trials chosen to be compared, with the command that adds or removes one (R4.2.4). */
export const useComparedTrials = () => {
  const [search] = useSearchParams();
  const changeSearch = useSearchChange();
  const toggle = useCallback(
    (trialId: string) => {
      changeSearch((current) => withToggledTrial(current, trialId));
    },
    [changeSearch],
  );
  return { chosen: comparedTrialsIn(search), toggle };
};

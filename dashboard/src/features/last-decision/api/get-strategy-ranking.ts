import { useQuery } from '@tanstack/react-query';
import { z } from 'zod';

import { readData, useApiClient } from '@/lib/api-client';
import { pageDataQuery } from '@/lib/react-query';
import { strategyDecisionOf } from '@/types/strategy-decision';

const cycleDocumentsSchema = z.object({
  documents: z.array(z.object({ step: z.string(), content: z.record(z.string(), z.unknown()) })),
});

/**
 * The ranking a classic strategy made in the cycle of the last decision, read from the documents of the cycle; none
 * for a cycle the agent decided (R7.2.5).
 */
export const useStrategyRanking = (flowId: string, plannedAt: string) => {
  const api = useApiClient();
  return useQuery({
    ...pageDataQuery('strategy-ranking', flowId, plannedAt),
    queryFn: async () => {
      const cycle = readData(
        await api.GET('/flows/{flow_id}/cycles/{planned_at}', {
          params: { path: { flow_id: flowId, planned_at: plannedAt } },
        }),
        cycleDocumentsSchema,
      );
      return (
        cycle.documents
          .map((document) => strategyDecisionOf(document.content))
          .find((decision) => decision !== undefined) ?? null
      );
    },
  });
};

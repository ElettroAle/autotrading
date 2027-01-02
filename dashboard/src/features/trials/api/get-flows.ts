import { useQuery } from '@tanstack/react-query';
import { z } from 'zod';

import { readData, useApiClient } from '@/lib/api-client';
import { ARCHIVED_STATUS } from '@/types/flow-status';
import { flowSummarySchema } from '@/types/flow-summary';

// Of the automatic universe only whether the flow is on it counts: it has no list of assets (R7.2.4). The model and
// the instructions are those of a flow that decides with the agent.
const flowSchema = flowSummarySchema.extend({
  asset_universe: z.object({ size: z.number() }).nullable(),
  model: z.object({ name: z.string() }).nullable(),
  instructions: z.string(),
});

export type TriableFlow = z.infer<typeof flowSchema>;

/** The flows a trial can be asked of: the archived ones are over. The API says which it refuses and why. */
export const useTriableFlows = () => {
  const api = useApiClient();
  return useQuery({
    queryKey: ['flows', 'triable'],
    queryFn: async () => readData(await api.GET('/flows'), z.array(flowSchema)),
    select: (flows) => flows.filter((flow) => flow.status !== ARCHIVED_STATUS),
  });
};

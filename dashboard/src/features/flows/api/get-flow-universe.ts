import { useQuery } from '@tanstack/react-query';
import { z } from 'zod';

import { readData, useApiClient } from '@/lib/api-client';
import { pageDataQuery } from '@/lib/react-query';

// The universe of a flow: the latest update and the next, null before the first cycle, the assets in force and those
// that entered and left at the latest; null for a flow with the list of assets (R7.2.4).
const flowUniverseSchema = z
  .object({
    parameters: z.object({
      size: z.number(),
      volume_days: z.number(),
      minimum_age_days: z.number(),
    }),
    updated_at: z.string().nullable(),
    next_update: z.string().nullable(),
    assets: z.array(z.string()),
    entered: z.array(z.string()),
    exited: z.array(z.string()),
  })
  .nullable();

export type FlowUniverse = NonNullable<z.infer<typeof flowUniverseSchema>>;

/** The automatic universe of the flow, as the API reads it (R7.2.4, ADR universo-automatico-degli-asset-per-volume). */
export const useFlowUniverse = (flowId: string) => {
  const api = useApiClient();
  return useQuery({
    ...pageDataQuery('flow-universe', flowId),
    queryFn: async () =>
      readData(
        await api.GET('/flows/{flow_id}/asset-universe', {
          params: { path: { flow_id: flowId } },
        }),
        flowUniverseSchema,
      ),
  });
};

import { useQuery } from '@tanstack/react-query';
import { z } from 'zod';

import { readData, useApiClient } from '@/lib/api-client';

const positionsSchema = z.object({
  positions: z.array(
    z.object({ asset: z.string(), side: z.string(), stop_price: z.string().nullable() }),
  ),
});

export type HeldPosition = z.infer<typeof positionsSchema>['positions'][number];

/**
 * The positions the flow holds now, read from the exchange: what a change of how the flow decides hands over to the new
 * strategy, which the confirmation lists (R7.1.1).
 */
export const useOpenPositions = (flowId: string) => {
  const api = useApiClient();
  return useQuery({
    queryKey: ['flow-state', flowId, 'held-positions'],
    queryFn: async () =>
      readData(
        await api.GET('/flows/{flow_id}/state', { params: { path: { flow_id: flowId } } }),
        positionsSchema,
      ),
  });
};

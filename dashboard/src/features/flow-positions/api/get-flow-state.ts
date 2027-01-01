import { useQuery } from '@tanstack/react-query';
import { z } from 'zod';

import { readData, useApiClient } from '@/lib/api-client';
import { pageDataQuery } from '@/lib/react-query';

const openPositionSchema = z.object({
  asset: z.string(),
  side: z.string(),
  size: z.string(),
  leverage: z.string(),
  entry_price: z.string(),
  margin: z.string(),
  unrealized_pnl: z.string(),
  unrealized_pnl_percent: z.string().nullable(),
  target_price: z.string().nullable(),
  stop_price: z.string().nullable(),
  invalidation: z.string().nullable(),
  max_profit_reached: z.string().nullable(),
  // The asset is shared with other flows of the account: the position is the quota of this one (R1.1.10).
  shared: z.boolean(),
});

// An order at limit still waiting on the exchange: sizes and price as text, the side and the kind in the words of the
// API (R1.5.6).
const waitingOrderSchema = z.object({
  asset: z.string(),
  side: z.string(),
  kind: z.string(),
  price: z.string(),
  size: z.string(),
  filled_size: z.string(),
  expires_at: z.string(),
});

const flowStateSchema = z.object({
  currency: z.string(),
  positions: z.array(openPositionSchema),
  waiting_orders: z.array(waitingOrderSchema),
});

export type OpenPosition = z.infer<typeof openPositionSchema>;
export type WaitingOrder = z.infer<typeof waitingOrderSchema>;

/** The state of the flow read from the exchange at the request, with its open positions, their exit plans, the
 * largest profit each reached when the stop of the flow follows the price and its orders at limit still waiting
 * (R1.6.1, R3.1.1, R5.5.1, R1.5.7).
 */
export const useFlowState = (flowId: string) => {
  const api = useApiClient();
  return useQuery({
    ...pageDataQuery('flow-state', flowId),
    queryFn: async () =>
      readData(
        await api.GET('/flows/{flow_id}/state', { params: { path: { flow_id: flowId } } }),
        flowStateSchema,
      ),
  });
};

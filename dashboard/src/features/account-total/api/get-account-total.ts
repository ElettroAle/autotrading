import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { z } from 'zod';

import { apiSearchOf, isComplete, type Period } from '@/components/ui/period-selector/use-period';
import { readData, useApiClient } from '@/lib/api-client';
import { pageDataQuery } from '@/lib/react-query';

const pointSchema = z.object({ instant: z.string(), value: z.string() });

const flowSchema = z.object({
  flow_id: z.string(),
  flow_name: z.string(),
  value: z.string(),
  gain: z.string(),
  weight_percent: z.string().nullable(),
  points: z.array(pointSchema),
});

const heldSchema = z.object({
  flow_id: z.string(),
  flow_name: z.string(),
  side: z.string(),
  size: z.string(),
  entry_price: z.string(),
  stop_price: z.string().nullable(),
  unrealized_pnl: z.string(),
});

// An asset whose quotas cancel each other out has no side (R1.1.10).
const assetSchema = z.object({
  asset: z.string(),
  side: z.string().nullable(),
  size: z.string(),
  long_size: z.string(),
  short_size: z.string(),
  unrealized_pnl: z.string(),
  quotas: z.array(heldSchema),
});

const accountTotalSchema = z.object({
  currency: z.string(),
  value: z.string(),
  gain: z.string(),
  gain_percent: z.string().nullable(),
  points: z.array(pointSchema),
  flows: z.array(flowSchema),
  assets: z.array(assetSchema),
});

export type AccountTotalData = z.infer<typeof accountTotalSchema>;
export type TotalPoint = z.infer<typeof pointSchema>;
export type TotalFlow = z.infer<typeof flowSchema>;
export type TotalAsset = z.infer<typeof assetSchema>;
export type HeldByFlow = z.infer<typeof heldSchema>;

/** The flows of the account together in the period of the page, as the API reads them (R2.2.9). */
export const useAccountTotal = (accountId: string, period: Period) => {
  const api = useApiClient();
  const search = apiSearchOf(period);
  return useQuery({
    ...pageDataQuery('accounts', accountId, 'total', search),
    queryFn: async () =>
      readData(
        await api.GET('/accounts/{account_id}/total', {
          params: { path: { account_id: accountId } },
          querySerializer: () => search,
        }),
        accountTotalSchema,
      ),
    enabled: isComplete(period),
    placeholderData: keepPreviousData,
  });
};

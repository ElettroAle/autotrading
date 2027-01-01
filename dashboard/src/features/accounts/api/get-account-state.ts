import { useQuery } from '@tanstack/react-query';
import { z } from 'zod';

import { readData, useApiClient } from '@/lib/api-client';
import { pageDataQuery } from '@/lib/react-query';

export const amountSchema = z.object({ amount: z.string(), currency: z.string() });

const quotaSchema = z.object({
  flow_id: z.string(),
  flow_name: z.string(),
  side: z.string(),
  size: z.string(),
  entry_price: z.string(),
  leverage: z.number(),
});

// A shared asset without a net position, as its quotas cancel each other out, has no side (R1.1.10).
const sharedAssetSchema = z.object({
  asset: z.string(),
  side: z.string().nullable(),
  size: z.string(),
  quotas: z.array(quotaSchema),
});

export type SharedAsset = z.infer<typeof sharedAssetSchema>;
export type AccountQuota = z.infer<typeof quotaSchema>;

const accountStateSchema = z.object({
  balance: amountSchema,
  shared_assets: z.array(sharedAssetSchema),
});

const useAccountState = <T>(
  accountId: string,
  select: (state: z.infer<typeof accountStateSchema>) => T,
) => {
  const api = useApiClient();
  return useQuery({
    ...pageDataQuery('accounts', accountId, 'state'),
    queryFn: async () =>
      readData(
        await api.GET('/accounts/{account_id}/state', {
          params: { path: { account_id: accountId } },
        }),
        accountStateSchema,
      ),
    select,
  });
};

/** The balance of one account read now from the exchange (R0.2.2): a query of its own, so it fails alone. */
export const useAccountBalance = (accountId: string) =>
  useAccountState(accountId, (state) => state.balance);

/** The assets the flows of the account share, with the quota of each flow (R1.1.10). */
export const useSharedAssets = (accountId: string) =>
  useAccountState(accountId, (state) => state.shared_assets);

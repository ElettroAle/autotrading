import { useQuery } from '@tanstack/react-query';
import { z } from 'zod';

import { readData, useApiClient } from '@/lib/api-client';

// An asset of the list of today: its place, its volume as text in the currency of the account (ADR 0018), its age.
const universeEntrySchema = z.object({
  rank: z.number(),
  asset: z.string(),
  volume: z.string(),
  age_days: z.number(),
});

export type UniverseEntry = z.infer<typeof universeEntrySchema>;

/** The account and the parameters of the list asked for; a parameter left out takes the default of the API. */
export type UniversePreviewRequest = {
  readonly accountId: string;
  readonly size?: number;
  readonly volumeDays?: number;
  readonly minimumAgeDays?: number;
  /** The flow being modified, which keeps its own assets in the list. */
  readonly flowId?: string;
};

/**
 * The universe the parameters choose today on the account, read only once the user asks for it, also before the flow
 * exists (R7.2.4, ADR universo-automatico-degli-asset-per-volume).
 */
export const useAssetUniversePreview = (request: UniversePreviewRequest | undefined) => {
  const api = useApiClient();
  return useQuery({
    queryKey: ['asset-universe', request],
    enabled: request !== undefined,
    queryFn: async () =>
      readData(
        await api.GET('/accounts/{account_id}/asset-universe', {
          params: {
            path: { account_id: request?.accountId ?? '' },
            query: {
              size: request?.size,
              volume_days: request?.volumeDays,
              minimum_age_days: request?.minimumAgeDays,
              flow_id: request?.flowId,
            },
          },
        }),
        z.array(universeEntrySchema),
      ),
  });
};

import { useQuery } from '@tanstack/react-query';
import { z } from 'zod';

import { readData, useApiClient } from '@/lib/api-client';
import { pageDataQuery } from '@/lib/react-query';
import { strategyKindSchema } from '@/types/classic-strategy';
import { flowSummarySchema } from '@/types/flow-summary';

export const FLOWS_QUERY_KEY = ['flows'];

export const flowSchema = flowSummarySchema.extend({
  account_id: z.string().nullable(),
  version: z.number(),
  // None for a flow that decides with a classic strategy, which the header names instead (R7.1.1).
  model: z.object({ name: z.string() }).nullable(),
  strategy_kind: strategyKindSchema,
  sources: z.array(
    z.object({
      name: z.string(),
      adapters: z.array(z.object({ name: z.string(), weight: z.number() })),
    }),
  ),
  // What a draft lacks to start, as the API declares it (ADR mancanze-della-bozza-dichiarate-dall-api).
  missing: z.array(z.string()),
});

export type Flow = z.infer<typeof flowSchema>;

export const flowsSchema = z.array(flowSchema);

/** The flows of the tenant of the user: the API answers only with those (R0.1.3). */
export const useFlows = () => {
  const api = useApiClient();
  return useQuery({
    ...pageDataQuery(...FLOWS_QUERY_KEY),
    queryFn: async () => readData(await api.GET('/flows'), flowsSchema),
  });
};

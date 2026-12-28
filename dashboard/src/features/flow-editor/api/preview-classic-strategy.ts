import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { z } from 'zod';

import { readData, useApiClient } from '@/lib/api-client';
import type { components } from '@/lib/api-schema';

export type PreviewRequest = components['schemas']['StrategyPreviewRequest'];

const previewSchema = z.object({
  summary: z.string().nullable(),
  refusals: z.array(z.object({ parameter: z.string(), reason: z.string() })),
  warnings: z.array(z.string()),
  sources: z.array(
    z.object({
      name: z.string(),
      adapters: z.array(
        z.object({
          name: z.string(),
          weight: z.number(),
          parameters: z.record(z.string(), z.union([z.number(), z.array(z.number())])),
        }),
      ),
    }),
  ),
});

export type StrategyPreview = z.infer<typeof previewSchema>;

/**
 * What the form shows of the classic strategy while the user fills it: the sentence that sums it up, the refusals of
 * its parameters, the warnings of coherence with the risk and the sources it activates, all computed by the API at
 * every change (R7.1.1, ADR 0116). The previous answer stays on screen while the next one comes.
 */
export const useStrategyPreview = (request: PreviewRequest) => {
  const api = useApiClient();
  return useQuery({
    queryKey: ['classic-strategies', 'preview', request],
    placeholderData: keepPreviousData,
    queryFn: async () =>
      readData(await api.POST('/classic-strategies/preview', { body: request }), previewSchema),
  });
};

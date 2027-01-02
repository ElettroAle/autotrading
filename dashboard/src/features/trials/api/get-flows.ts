import { useQuery } from '@tanstack/react-query';
import { z } from 'zod';

import { readData, useApiClient } from '@/lib/api-client';
import { assignedStrategySchema } from '@/types/classic-strategy';

const flowSchema = z.object({
  id: z.string(),
  name: z.string(),
  status: z.string(),
  assets: z.array(z.string()),
  allocated_capital: z.string().nullable(),
  classic_strategy: assignedStrategySchema.nullable(),
});

export type TriableFlow = z.infer<typeof flowSchema>;

const ARCHIVED = 'archiviato';

/** The flows a trial can be asked of: the archived ones are over. The API says which it refuses and why. */
export const useTriableFlows = () => {
  const api = useApiClient();
  return useQuery({
    queryKey: ['flows', 'triable'],
    queryFn: async () => readData(await api.GET('/flows'), z.array(flowSchema)),
    select: (flows) => flows.filter((flow) => flow.status !== ARCHIVED),
  });
};

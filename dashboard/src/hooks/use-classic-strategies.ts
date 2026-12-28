import { useQuery } from '@tanstack/react-query';
import { z } from 'zod';

import { readData, useApiClient } from '@/lib/api-client';

const strategyParameterSchema = z.object({
  key: z.string(),
  label: z.string(),
  group: z.string(),
  // What the parameter does, as the strategy declares it: the text of its info button (R7.1.1).
  info: z.string(),
  kind: z.string(),
  default: z.string().nullable(),
  // The values admitted, in the words the refusal uses: "da 0 a 20".
  allowed: z.string(),
  choices: z.array(z.string()),
  optional: z.boolean(),
});

export type StrategyParameter = z.infer<typeof strategyParameterSchema>;

const classicStrategySchema = z.object({
  key: z.string(),
  name: z.string(),
  description: z.string(),
  labels: z.array(z.string()),
  parameters: z.array(strategyParameterSchema),
  presets: z.array(
    z.object({ name: z.string(), parameters: z.record(z.string(), z.string().nullable()) }),
  ),
});

export type ClassicStrategy = z.infer<typeof classicStrategySchema>;

/** The catalog of the classic strategies, with their parameters and their presets (R7.1.1, R7.2.6). */
export const useClassicStrategies = () => {
  const api = useApiClient();
  return useQuery({
    queryKey: ['classic-strategies'],
    queryFn: async () =>
      readData(await api.GET('/classic-strategies'), z.array(classicStrategySchema)),
  });
};

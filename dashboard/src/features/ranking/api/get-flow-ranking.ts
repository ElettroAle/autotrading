import { useQuery } from '@tanstack/react-query';
import { z } from 'zod';

import { apiSearchOf, isComplete, type Period } from '@/components/ui/period-selector/use-period';
import { readData, useApiClient } from '@/lib/api-client';
import { pageDataQuery } from '@/lib/react-query';

const rowSchema = z.object({
  flow_id: z.string(),
  flow_name: z.string(),
  return_percent: z.string().nullable(),
  max_drawdown_percent: z.string(),
  pnl: z.string(),
  total_fees: z.string(),
  win_rate_percent: z.string().nullable(),
  operations: z.number(),
  model_cost_usd: z.string(),
  model_calls_without_cost: z.number(),
  // How the flow decides: the kind, the model or the strategy, the preset of the strategy (R7.1.1).
  strategy_kind: z.string().nullish(),
  decider: z.string().nullish(),
  strategy_preset: z.string().nullish(),
  // A completed trial ranked beside the flows, with the period it replayed (R4.2.4).
  kind: z.string().nullish(),
  trial_id: z.string().nullish(),
  trial_since: z.string().nullish(),
  trial_until: z.string().nullish(),
  potentially_tainted: z.boolean().nullish(),
});

export type FlowRankingRow = z.infer<typeof rowSchema>;

const rankingSchema = z.array(rowSchema);

/** The ranking of the flows over a period, as the API computes it (ADR 0135); a range waits for both its days. */
export const useFlowRanking = (period: Period, withTrials: boolean) => {
  const api = useApiClient();
  return useQuery({
    ...pageDataQuery('flow-ranking', period, withTrials),
    queryFn: async () =>
      readData(
        await api.GET('/flows/ranking', {
          querySerializer: () =>
            `${apiSearchOf(period)}${withTrials ? '&include_trials=true' : ''}`,
        }),
        rankingSchema,
      ),
    enabled: isComplete(period),
  });
};

import { useQuery } from '@tanstack/react-query';
import { z } from 'zod';

import { readData, useApiClient } from '@/lib/api-client';
import { pageDataQuery } from '@/lib/react-query';
import { strategyKindSchema } from '@/types/classic-strategy';

const configurationSchema = z.object({
  version: z.number(),
  assets: z.array(z.string()),
  cycle_minutes: z.number(),
  // None for a flow that decides with a classic strategy (R7.1.1).
  model: z.object({ name: z.string(), parameters: z.record(z.string(), z.string()) }).nullable(),
  // Every active source with the adapters chosen, each with its weight and its parameters (R4.1.1).
  sources: z.array(
    z.object({
      name: z.string(),
      adapters: z.array(
        z.object({
          name: z.string(),
          weight: z.number(),
          // A list parameter arrives as its list (ADR parametri-delle-fonti-come-liste-libere).
          parameters: z.record(z.string(), z.union([z.number(), z.array(z.number())])),
        }),
      ),
    }),
  ),
  instructions: z.string(),
  risk_limits: z.object({
    max_leverage: z.number().nullable(),
    max_margin_exposure_percent: z.string().nullable(),
    max_value_exposure_percent: z.string().nullable(),
    max_total_margin_exposure_percent: z.string().nullable(),
    max_total_value_exposure_percent: z.string().nullable(),
  }),
  default_stop_loss_percent: z.string(),
  default_take_profit_percent: z.string().nullable(),
  minimum_confidence: z.number().nullable(),
  allocated_capital: z.string().nullable(),
  bring_to_minimum: z.boolean(),
  partial_close: z.boolean(),
  system_prompt: z.string(),
  system_prompt_is_default: z.boolean(),
  max_consecutive_failures: z.number().nullable(),
  max_daily_loss_percent: z.string().nullable(),
  max_drawdown_percent: z.string().nullable(),
  openings_resume: z.enum(['manual', 'next_day']),
  memory: z.object({
    active: z.boolean(),
    decisions: z.number(),
    days: z.number(),
    text_length: z.number().nullable(),
    all_decisions: z.boolean(),
    summary: z.boolean(),
    other_assets: z.boolean(),
  }),
  trailing_stop: z.object({
    distance_percent: z.string().nullable(),
    activation_percent: z.string().nullable(),
    breakeven_percent: z.string().nullable(),
    max_profit_in_context: z.boolean(),
  }),
  consecutive_loss_limit: z
    .object({
      max_consecutive_losses: z.number(),
      loss_window_hours: z.number(),
      block_minutes: z.number(),
      count_scope: z.enum(['asset', 'flusso']),
    })
    .nullable(),
  account_exposure_for_agent: z.boolean(),
  fees_for_agent: z.boolean(),
  // At market unless the user chooses the limit, which waits for its minutes (R1.5.6).
  execution: z.object({
    mode: z.enum(['market', 'limit']),
    limit_wait_minutes: z.number().nullable(),
  }),
  // HH:MM UTC the cycles start at, null when they start from the start of the flow (R1.1.9).
  cycle_start_time: z.string().nullable(),
  // How the version decides; the parameters of a classic strategy the API reports changed by their own name (R7.1.1).
  strategy_kind: strategyKindSchema,
  classic_strategy: z.object({ name: z.string(), preset: z.string().nullable() }).nullable(),
  // The automatic universe of the assets, null for a version with the list (R7.2.4).
  asset_universe: z
    .object({ size: z.number(), volume_days: z.number(), minimum_age_days: z.number() })
    .nullable(),
});

export type Configuration = z.infer<typeof configurationSchema>;

/** One configuration version of the flow, read as the API keeps it (R1.1.3). */
export const useFlowVersion = (flowId: string, version: number) => {
  const api = useApiClient();
  return useQuery({
    ...pageDataQuery('flows', flowId, 'versions', version),
    queryFn: async () =>
      readData(
        await api.GET('/flows/{flow_id}/versions/{version}', {
          params: { path: { flow_id: flowId, version } },
        }),
        configurationSchema,
      ),
  });
};

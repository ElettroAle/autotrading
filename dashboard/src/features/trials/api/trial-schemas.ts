import { z } from 'zod';

// Numbers travel as strings, so no precision is lost on the way (ADR 0018).
export const trialSchema = z.object({
  id: z.string(),
  flow_id: z.string(),
  flow_name: z.string(),
  status: z.string(),
  since: z.string(),
  until: z.string(),
  capital: z.string(),
  slippage_percent: z.string(),
  classic_strategy: z.string().nullable(),
  parameters: z.record(z.string(), z.string().nullable()),
  preset: z.string().nullable(),
  assets: z.array(z.string()).nullable(),
  cycles_done: z.number(),
  cycles_total: z.number(),
  failure: z.string().nullable(),
  notes: z.array(z.string()),
});

export type Trial = z.infer<typeof trialSchema>;

export const listedTrialSchema = trialSchema.extend({
  return_percent: z.string().nullable(),
  max_drawdown_percent: z.string().nullable(),
});

export type ListedTrial = z.infer<typeof listedTrialSchema>;

const positionSchema = z.object({
  asset: z.string(),
  side: z.string(),
  leverage: z.number(),
  opened_at: z.string(),
  open_price: z.string(),
  closed_at: z.string(),
  close_price: z.string(),
  net_pnl: z.string(),
  reason: z.string(),
});

export type TrialPosition = z.infer<typeof positionSchema>;

export const trialDetailSchema = z.object({
  trial: trialSchema,
  statistics: z
    .object({
      return_percent: z.string().nullable(),
      max_drawdown_percent: z.string(),
      operations: z.number(),
      win_rate_percent: z.string().nullable(),
      total_fees: z.string(),
      funding: z.string(),
      btc_return_percent: z.string().nullable(),
    })
    .nullable(),
  equity: z.array(
    z.object({
      at: z.string(),
      equity: z.string(),
      change_percent: z.string().nullable(),
      btc_value: z.string().nullable(),
    }),
  ),
  positions: z.array(positionSchema),
});

export type TrialDetail = z.infer<typeof trialDetailSchema>;

export const trialCycleSchema = z.object({
  planned_at: z.string(),
  outcome: z.string(),
  decisions: z.array(
    z.object({
      asset: z.string(),
      action: z.string(),
      direction: z.string().nullable(),
      reasoning: z.string(),
    }),
  ),
  failure: z.string().nullable(),
});

export type TrialCycle = z.infer<typeof trialCycleSchema>;

const OPEN_STATUSES: readonly string[] = ['in coda', 'in esecuzione'];

/** Whether the trial may still simulate cycles: it shows its progress and is cancelled. */
export const isOpen = (trial: Trial): boolean => OPEN_STATUSES.includes(trial.status);

export const COMPLETED = 'conclusa';

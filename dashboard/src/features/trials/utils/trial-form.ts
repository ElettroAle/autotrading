import { z } from 'zod';

export const formSchema = z.object({
  period: z.enum(['1m', '3m', '6m', 'dates']),
  from: z.string(),
  to: z.string(),
  capital: z.string(),
  slippage: z.string(),
  strategy: z.string(),
  preset: z.string(),
  parameters: z.record(z.string(), z.string()),
  assets: z.array(z.string()),
  model: z.string(),
  instructions: z.string(),
});

export type TrialFormValues = z.infer<typeof formSchema>;

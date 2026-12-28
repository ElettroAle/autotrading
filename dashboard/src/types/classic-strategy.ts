import { z } from 'zod';

/** How a flow decides: with the agent, with a classic strategy of the catalog or with the rules of the user (R7.1.1). */
export const strategyKindSchema = z.enum(['discrezionale', 'classica', 'a_regole']);

/**
 * The classic strategy of a flow as the API gives it: the strategy of the catalog with the value of every parameter,
 * the preset it started from, whether it differs from it and the sentence that sums it up (R7.1.1).
 */
export const assignedStrategySchema = z.object({
  strategy: z.string(),
  name: z.string(),
  parameters: z.record(z.string(), z.string().nullable()),
  preset: z.string().nullable(),
  modified: z.boolean(),
  summary: z.string(),
});

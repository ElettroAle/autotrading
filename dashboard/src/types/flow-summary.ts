import { z } from 'zod';

import { assignedStrategySchema } from '@/types/classic-strategy';

/** What every list of flows needs of one, as the API gives it. */
export const flowSummarySchema = z.object({
  id: z.string(),
  name: z.string(),
  status: z.string(),
  assets: z.array(z.string()),
  allocated_capital: z.string().nullable(),
  classic_strategy: assignedStrategySchema.nullable(),
});

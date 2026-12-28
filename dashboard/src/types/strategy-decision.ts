import { z } from 'zod';

/**
 * The decision of a classic strategy for a cycle, as the journal of the worker records it in place of the answer of the
 * model: for every asset its place in the ranking, the value read, the category, the position it had, the action and
 * the reason, and the note of a cycle that keeps everything (R7.1.1, R7.2.5).
 */
export const strategyDecisionSchema = z.object({
  strategia: z.string(),
  valore: z.string(),
  nota: z.string().nullable(),
  asset: z.array(
    z.object({
      asset: z.string(),
      posto: z.number().nullable(),
      valore: z.string().nullable(),
      categoria: z.string(),
      posizione: z.string().nullable(),
      azione: z.string(),
      motivo: z.string(),
    }),
  ),
});

export type StrategyDecision = z.infer<typeof strategyDecisionSchema>;

const strategyDocumentSchema = z.object({ decisione_della_strategia: strategyDecisionSchema });

/** The decision of the strategy a document of the cycle holds; none for a document of the agent. */
export const strategyDecisionOf = (content: unknown): StrategyDecision | undefined =>
  strategyDocumentSchema.safeParse(content).data?.decisione_della_strategia;

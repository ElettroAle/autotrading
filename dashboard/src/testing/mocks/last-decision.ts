import { STEPS, type FakeCycle, type FakeDecision } from './cycles';

/**
 * The last decision of a flow as the API gives it (ADR decisioni-del-ciclo-registrate-per-asset): the decisions of
 * its most recent completed cycle that has any, one by asset, read from the document of the decision; null before.
 */

const OPENING = 'apri';
export const COMPLETED = 'concluso';

type FakeStrategyAsset = {
  readonly asset: string;
  readonly azione: string;
  readonly motivo: string;
};

// A classic strategy records its decision for every asset, with no confidence (R7.1.1).
const strategyDecisionsOf = (content: Record<string, unknown>): FakeDecision[] | undefined => {
  const decision = content.decisione_della_strategia as { asset: FakeStrategyAsset[] } | undefined;
  return decision?.asset.map(({ asset, azione, motivo }) => ({
    asset,
    action: azione,
    reasoning: motivo,
  }));
};

export const decisionsOf = (cycle: FakeCycle): FakeDecision[] => {
  const document = cycle.documents.find((each) => each.step === STEPS.agentDecision);
  if (document === undefined) {
    return [];
  }
  return (
    strategyDecisionsOf(document.content) ??
    (document.content.decisioni as FakeDecision[] | undefined) ??
    []
  );
};

export const decisionResponse = (decision: FakeDecision) => ({
  asset: decision.asset,
  action: decision.action,
  direction: decision.action === OPENING ? (decision.opening?.direction ?? null) : null,
  confidence: decision.confidence ?? null,
  reasoning: decision.reasoning,
});

export const lastDecisionOf = (cycles: FakeCycle[]) => {
  const decided = cycles
    .filter((cycle) => cycle.outcome === COMPLETED && decisionsOf(cycle).length > 0)
    .toSorted((one, other) => Date.parse(other.planned_at) - Date.parse(one.planned_at));
  const latest = decided[0];
  if (latest === undefined) {
    return null;
  }
  return { planned_at: latest.planned_at, decisions: decisionsOf(latest).map(decisionResponse) };
};

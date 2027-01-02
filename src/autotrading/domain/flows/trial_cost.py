"""What the model calls of a trial are expected to cost, before it starts (R4.2.1, ADR
prove-dei-flussi-discrezionali).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from autotrading.domain.flows.flow_cost import CycleCost

# The typical size of a request, priced by the catalog for a flow that never called the model.
TYPICAL_INPUT_TOKENS = 8000
TYPICAL_OUTPUT_TOKENS = 1000
# How many of the latest calls of the flow the mean is taken over.
LATEST_CALLS = 20
FROM_LATEST_CALLS = "media delle ultime chiamate del flusso"
FROM_CATALOG_PRICES = "prezzi del catalogo per una richiesta tipica"


@dataclass(frozen=True, slots=True)
class TrialCostEstimate:
    """The calls a trial will make and what they should cost; no total when nobody knows the price of a call."""

    model_calls: int
    total_usd: Decimal | None
    basis: str | None

    @classmethod
    def without_model(cls) -> TrialCostEstimate:
        """A classic strategy calls no model."""
        return cls(0, Decimal(0), None)

    @classmethod
    def of(cls, calls: int, past: Sequence[CycleCost], typical_call_usd: Decimal | None) -> TrialCostEstimate:
        """The mean of the latest calls of the flow whose cost is known, otherwise the typical one."""
        recent = _known_costs(past)[-LATEST_CALLS:]
        if recent:
            return cls(calls, sum(recent, Decimal(0)) / len(recent) * calls, FROM_LATEST_CALLS)
        if typical_call_usd is None:
            return cls(calls, None, None)
        return cls(calls, typical_call_usd * calls, FROM_CATALOG_PRICES)


def _known_costs(past: Sequence[CycleCost]) -> list[Decimal]:
    """The oldest first."""
    ordered = sorted(past, key=lambda each: each.planned_at.timestamp())
    return [each.cost.cost_usd for each in ordered if each.cost is not None and each.cost.cost_usd is not None]

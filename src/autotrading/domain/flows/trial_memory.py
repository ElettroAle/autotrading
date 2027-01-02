"""The memory of the agent in a trial: only what the trial itself decided and did, empty at its start (R4.2.1, ADR
prove-dei-flussi-discrezionali).
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from autotrading.domain.flows.closed_position import ClosedPosition
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.memory_entry import OpenedPosition, PastDecision
from autotrading.domain.flows.recorded_decision import DecisionAction, RecordedDecision
from autotrading.domain.flows.statistics_period import TimeWindow

# The price each order of the trial was executed at, by the instant of its cycle and its asset.
type ExecutedPrices = Mapping[tuple[datetime, str], Decimal]


@dataclass(frozen=True, slots=True)
class _Remembered:
    planned_at: datetime
    decisions: tuple[RecordedDecision, ...]


class TrialMemory:
    """The decisions of the completed cycles of one trial and what came of them, in the memory of the process: the same
    readings the cycle of a flow takes from its records, never those of the real flow.
    """

    def __init__(self, closed: Callable[[], Sequence[ClosedPosition]], prices: Callable[[], ExecutedPrices]) -> None:
        self._closed = closed
        self._prices = prices
        self._remembered: list[_Remembered] = []

    def remember(self, planned_at: datetime, decisions: tuple[RecordedDecision, ...]) -> None:
        self._remembered.append(_Remembered(planned_at, decisions))

    def past_decisions(
        self,
        flow_id: UUID,  # noqa: ARG002 - one memory, one trial
        window: TimeWindow,
        actions: frozenset[DecisionAction],
    ) -> list[PastDecision]:
        """Newest first."""
        prices, closed = self._prices(), self._closed()
        return [
            _past(cycle.planned_at, decision, prices, closed)
            for cycle in reversed(self._remembered)
            if window.contains(cycle.planned_at)
            for decision in cycle.decisions
            if decision.action in actions
        ]

    def closed_within(
        self,
        flow_id: FlowId,  # noqa: ARG002 - one memory, one trial
        window: TimeWindow,
    ) -> list[ClosedPosition]:
        return [position for position in self._closed() if window.contains(position.closing.at)]


def _past(
    planned_at: datetime,
    decision: RecordedDecision,
    prices: ExecutedPrices,
    closed: Sequence[ClosedPosition],
) -> PastDecision:
    price = prices.get((planned_at, decision.asset))
    of_asset = [position for position in closed if position.asset == decision.asset]
    ended = [position for position in of_asset if position.closing.at == planned_at]
    return PastDecision.of(planned_at, decision, price, _pnl(ended), _opened_by(planned_at, price, of_asset))


def _opened_by(planned_at: datetime, price: Decimal | None, of_asset: Sequence[ClosedPosition]) -> OpenedPosition:
    """The order of the cycle executed at its instant, and what the positions it opened left, once closed."""
    executed_at = planned_at if price is not None else None
    opened = [position for position in of_asset if position.opening.cycle == planned_at]
    if not opened:
        return OpenedPosition(executed_at)
    last = opened[-1]
    return OpenedPosition(executed_at, _pnl(opened), last.reason, closed_at=last.closing.at)


def _pnl(positions: Sequence[ClosedPosition]) -> Decimal | None:
    if not positions:
        return None
    return sum((position.net_pnl for position in positions), Decimal(0))

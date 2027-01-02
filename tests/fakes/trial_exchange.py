"""Fake of the exchange of one trial: the account and the closed positions the test decides, keeping what is asked."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from autotrading.application.flows.ports import TrialAccount
from autotrading.domain.flows.closed_position import ClosedPosition
from autotrading.domain.flows.cycle_order import CycleOrder
from autotrading.domain.flows.risk_check import AssetLimits
from autotrading.domain.flows.trial_results import TrialExecution

NOTHING_HELD = TrialAccount(Decimal(500), Decimal(500), (), Decimal(0), Decimal(0), Decimal(0), frozendict({}))


@dataclass
class FakeTrialExchangeAdapter:
    instant: datetime
    held: TrialAccount = NOTHING_HELD
    closings: tuple[ClosedPosition, ...] = ()
    exits: list[tuple[str, ...]] = field(default_factory=list)

    def now(self) -> datetime:
        return self.instant

    def advance(self, until: datetime) -> None:
        self.instant = until

    def account(self) -> TrialAccount:
        return self.held

    def limits(self, asset: str) -> AssetLimits | None:  # noqa: ARG002 - no limit on any asset
        return None

    def execute(
        self,
        flow_id: UUID,  # noqa: ARG002 - the signature of the port
        planned_at: datetime,  # noqa: ARG002
        orders: Sequence[CycleOrder],  # noqa: ARG002
    ) -> tuple[TrialExecution, ...]:
        return ()

    def close_exits(self, assets: tuple[str, ...]) -> None:
        self.exits.append(assets)

    def closed(self) -> tuple[ClosedPosition, ...]:
        return self.closings

    def executed_prices(self) -> Mapping[tuple[datetime, str], Decimal]:
        return {}

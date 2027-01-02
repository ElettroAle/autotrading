"""What the loss thresholds of one trial keep while it runs: its equities and its suspended openings (R3.2.2)."""

from datetime import datetime
from uuid import UUID

from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.loss_guard import LossReferences
from autotrading.domain.flows.openings_suspension import NOT_SUSPENDED, OpeningsStatus, OpeningsSuspension


class TrialLedger:
    def __init__(self) -> None:
        self._equities: list[EquitySnapshot] = []
        self._status = NOT_SUSPENDED

    def record(self, snapshot: EquitySnapshot) -> None:
        self._equities.append(snapshot)

    def loss_references(
        self,
        flow_id: UUID,  # noqa: ARG002 - one ledger, one trial
        daily_since: datetime,
        peak_since: datetime,
        now: datetime,
    ) -> LossReferences:
        return LossReferences.among(self._equities, daily_since, peak_since, now)

    def status(self, flow_id: UUID) -> OpeningsStatus:  # noqa: ARG002 - one ledger, one trial
        return self._status

    def suspend(self, flow_id: UUID, suspension: OpeningsSuspension) -> None:  # noqa: ARG002
        self._status = OpeningsStatus(suspension, self._status.resumed_at)

    def resume(self, flow_id: UUID, resumed_at: datetime) -> None:  # noqa: ARG002
        self._status = OpeningsStatus(None, resumed_at)

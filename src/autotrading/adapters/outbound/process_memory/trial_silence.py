"""What a trial does not do: no notice to the user, no order waiting between the cycles, no ledger of an account and no
cycle of a flow is recorded (ADR le-prove-sono-entita-proprie-del-contesto-flows).
"""

# The parameters are the signatures of the ports of the cycle, which a trial leaves unused.
# ruff: noqa: ARG002

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from autotrading.domain.flows.cycle_record import CycleRecord
from autotrading.domain.sources.price_forecast import PriceForecast


class ProcessMemoryTrialOpeningsSuspendedNoticeAdapter:
    def execute(self, flow_id: UUID, flow_name: str, reason: str) -> None:
        return None


class ProcessMemoryTrialOpeningReducedNoticeAdapter:
    def execute(
        self, flow_id: UUID, flow_name: str, asset: str, requested_margin: Decimal, approved_margin: Decimal
    ) -> None:
        return None


class ProcessMemoryTrialOpeningBlockedNoticeAdapter:
    def execute(self, flow_id: UUID, flow_name: str, asset: str, cause: str) -> None:
        return None


class ProcessMemoryTrialWaitingOrdersAdapter:
    def execute(self, flow_id: UUID) -> None:
        return None


class ProcessMemoryTrialExecutionsRecorderAdapter:
    def execute(self, command: object) -> None:
        return None


class ProcessMemoryTrialCycleRepositoryAdapter:
    """The runner saves the record each cycle gives back, with the progress of the trial."""

    def claim(self, flow_id: UUID, planned_at: datetime) -> bool:
        return True

    def record(self, record: CycleRecord) -> None:
        return None


class ProcessMemoryTrialForecastRepositoryAdapter:
    """A trial records no forecast: nothing of it is measured against the market of today."""

    def add(self, forecast: PriceForecast) -> None:
        pass

    def expired_without_actual(self, now: datetime) -> list[PriceForecast]:
        return []

    def record_actual(self, forecast: PriceForecast) -> None:
        pass

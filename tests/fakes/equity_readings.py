"""Fake of the repository of the values read between the cycles: those of every tenant, bound to one per request."""

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from autotrading.application.flows.errors import EquityReadingNotRecordedError
from autotrading.domain.flows.equity_reading import EquityReading
from autotrading.domain.flows.statistics_period import TimeWindow
from autotrading.domain.tenancy.tenant_id import TenantId


class EquityReadingStore:
    def __init__(self) -> None:
        self.readings: dict[tuple[TenantId, UUID, datetime], EquityReading] = {}
        # The database refuses every write while set.
        self.failing = False


class InMemoryEquityReadingRepositoryAdapter:
    """Bound to one tenant, like the real adapter under row level security; an instant keeps its first value."""

    def __init__(self, store: EquityReadingStore, tenant_id: TenantId) -> None:
        self._store = store
        self._tenant_id = tenant_id

    def record(self, readings: Sequence[EquityReading]) -> None:
        if self._store.failing:
            raise EquityReadingNotRecordedError
        for reading in readings:
            self._store.readings.setdefault((self._tenant_id, reading.flow_id, reading.read_at), reading)

    def of_flow(self, flow_id: UUID, window: TimeWindow) -> list[EquityReading]:
        return sorted(
            (
                reading
                for (tenant_id, owner, _), reading in self._store.readings.items()
                if tenant_id == self._tenant_id and owner == flow_id and window.contains(reading.read_at)
            ),
            key=lambda reading: reading.read_at,
        )

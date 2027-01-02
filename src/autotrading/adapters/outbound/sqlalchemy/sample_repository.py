from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import Engine, RowMapping, insert, select

from autotrading.adapters.outbound.sqlalchemy.tables import source_samples
from autotrading.adapters.outbound.sqlalchemy.tenant_transaction import tenant_transaction
from autotrading.domain.sources.source_sample import CycleReference, SourceSample
from autotrading.domain.tenancy.tenant_id import TenantId


class SqlAlchemySampleRepositoryAdapter:
    """Bound to the tenant of the flow: every transaction declares it, and row level security does the rest (R1.3.8)."""

    def __init__(self, engine: Engine, tenant_id: TenantId) -> None:
        self._engine = engine
        self._tenant_id = tenant_id

    def add(self, samples: Sequence[SourceSample]) -> None:
        if not samples:
            return
        rows = [_row_of(sample, self._tenant_id) for sample in samples]
        with tenant_transaction(self._engine, self._tenant_id) as connection:
            connection.execute(insert(source_samples), rows)

    def samples_of(self, flow_id: UUID, after: datetime, until: datetime) -> Sequence[SourceSample]:
        query = (
            select(source_samples)
            .where(
                source_samples.c.flow_id == flow_id,
                source_samples.c.cycle_planned_at > after,
                source_samples.c.cycle_planned_at <= until,
            )
            .order_by(source_samples.c.id)
        )
        with tenant_transaction(self._engine, self._tenant_id) as connection:
            return tuple(_sample_of(row) for row in connection.execute(query).mappings())


def _row_of(sample: SourceSample, tenant_id: TenantId) -> dict[str, object]:
    return {
        "tenant_id": tenant_id.value,
        "flow_id": sample.cycle.flow_id,
        "cycle_planned_at": sample.cycle.planned_at,
        "source": sample.source,
        "adapter": sample.adapter,
        "asset": sample.asset,
        "reference_at": sample.reference_at,
        "collected_at": sample.collected_at,
        "sample_values": dict(sample.values),
    }


def _sample_of(row: RowMapping) -> SourceSample:
    return SourceSample(
        CycleReference(row["flow_id"], row["cycle_planned_at"]),
        row["source"],
        row["adapter"],
        row["asset"],
        row["reference_at"],
        row["collected_at"],
        row["sample_values"],
    )

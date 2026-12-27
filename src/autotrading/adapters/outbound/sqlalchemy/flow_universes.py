from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Connection, Engine, RowMapping, func, insert, select

from autotrading.adapters.outbound.sqlalchemy.tables import flow_universes
from autotrading.application.tenancy.errors import CrossTenantAccessError
from autotrading.domain.flows.asset_universe import UniverseUpdate
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.tenancy.tenant_id import TenantId


class SqlAlchemyFlowUniverseRepositoryAdapter:
    """The updates of the automatic universes of the flows of one tenant, one row each under row level security; the
    latest is the universe in force, whose assets the repository of the flows reads with the flow (R7.2.4, ADR
    universo-automatico-degli-asset-per-volume)."""

    def __init__(self, engine: Engine, tenant_id: TenantId) -> None:
        self._engine = engine
        self._tenant_id = tenant_id

    def latest(self, flow_id: FlowId) -> UniverseUpdate | None:
        query = (
            select(flow_universes)
            .where(flow_universes.c.flow_id == flow_id.value)
            .order_by(flow_universes.c.updated_at.desc())
            .limit(1)
        )
        with self._transaction() as connection:
            row = connection.execute(query).mappings().first()
        return None if row is None else update_of(row)

    def add(self, flow: Flow, update: UniverseUpdate) -> None:
        if flow.tenant_id != self._tenant_id:
            raise CrossTenantAccessError
        statement = insert(flow_universes).values(
            tenant_id=flow.tenant_id.value,
            flow_id=flow.id.value,
            updated_at=update.updated_at,
            assets=list(update.assets),
            entered=list(update.entered),
            exited=list(update.exited),
        )
        with self._transaction() as connection:
            connection.execute(statement)

    @contextmanager
    def _transaction(self) -> Iterator[Connection]:
        with self._engine.begin() as connection:
            # Local to the transaction: a pooled connection never carries the tenant of a previous request.
            connection.execute(select(func.set_config("app.tenant_id", str(self._tenant_id.value), True)))
            yield connection


def update_of(row: RowMapping) -> UniverseUpdate:
    return UniverseUpdate(row["updated_at"], tuple(row["assets"]), tuple(row["entered"]), tuple(row["exited"]))

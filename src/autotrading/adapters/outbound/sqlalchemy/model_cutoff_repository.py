from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import date

from sqlalchemy import Connection, Engine, delete, func, select
from sqlalchemy.dialects.postgresql import insert

from autotrading.adapters.outbound.sqlalchemy.tables import model_cutoffs
from autotrading.domain.tenancy.tenant_id import TenantId


class SqlAlchemyModelCutoffRepositoryAdapter:
    """The training cutoffs one tenant declared for models, under row level security (R4.2.5)."""

    def __init__(self, engine: Engine, tenant_id: TenantId) -> None:
        self._engine = engine
        self._tenant_id = tenant_id

    def declared(self) -> Mapping[str, date]:
        with self._transaction() as connection:
            rows = connection.execute(select(model_cutoffs.c.model, model_cutoffs.c.cutoff))
            return {row.model: row.cutoff for row in rows}

    def declare(self, model: str, cutoff: date) -> None:
        statement = insert(model_cutoffs).values(tenant_id=self._tenant_id.value, model=model, cutoff=cutoff)
        replacing = statement.on_conflict_do_update(
            index_elements=[model_cutoffs.c.tenant_id, model_cutoffs.c.model], set_={"cutoff": cutoff}
        )
        with self._transaction() as connection:
            connection.execute(replacing)

    def withdraw(self, model: str) -> None:
        with self._transaction() as connection:
            connection.execute(delete(model_cutoffs).where(model_cutoffs.c.model == model))

    @contextmanager
    def _transaction(self) -> Iterator[Connection]:
        with self._engine.begin() as connection:
            # Local to the transaction: a pooled connection never carries the tenant of a previous request.
            connection.execute(select(func.set_config("app.tenant_id", str(self._tenant_id.value), True)))
            yield connection

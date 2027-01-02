from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Connection, Engine, func, select

from autotrading.domain.tenancy.tenant_id import TenantId


@contextmanager
def tenant_transaction(engine: Engine, tenant_id: TenantId) -> Iterator[Connection]:
    """A transaction that declares its tenant, for row level security."""
    with engine.begin() as connection:
        # Local to the transaction: a pooled connection never carries the tenant of a previous one.
        connection.execute(select(func.set_config("app.tenant_id", str(tenant_id.value), True)))
        yield connection

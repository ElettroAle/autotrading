"""Every transaction of a tenant declares it, for row level security."""

from sqlalchemy import create_engine, event

from autotrading.adapters.outbound.sqlalchemy.tenant_transaction import tenant_transaction
from autotrading.domain.tenancy.tenant_id import TenantId


def test_a_transaction_of_a_tenant_declares_it_before_anything_else() -> None:
    # SQLite stands for PostgreSQL only to run the statement: set_config is registered as a function of its own.
    engine = create_engine("sqlite://")
    declared: list[tuple[str, str, int]] = []
    event.listen(
        engine,
        "connect",
        lambda connection, _: connection.create_function(
            "set_config", 3, lambda name, value, local: declared.append((name, value, local))
        ),
    )
    tenant_id = TenantId.new()

    with tenant_transaction(engine, tenant_id) as connection:
        assert connection.in_transaction()
        assert declared == [("app.tenant_id", str(tenant_id.value), 1)]

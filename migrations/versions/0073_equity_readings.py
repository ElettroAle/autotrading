"""The value of every flow read between its cycles, partitioned by month, under row level security.

The partitions of the months up to the end of 2030 exist from the start, and a default partition takes any instant
beyond them, as for the equity of the cycles.
R2.2.8, ADR valore-dei-flussi-registrato-dal-controllo-dei-conti.

Revision ID: 0073
Revises: 0072
"""

from datetime import date

import sqlalchemy as sa
from alembic import op

revision = "0073"
down_revision = "0072"
branch_labels = None
depends_on = None

APPLICATION_ROLE = "autotrading_app"
TENANT_OF_TRANSACTION = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"
FIRST_MONTH = date(2026, 12, 1)
LAST_MONTH = date(2030, 12, 1)


def _next_month(month: date) -> date:
    return date(month.year + month.month // 12, month.month % 12 + 1, 1)


def _months() -> list[date]:
    months, month = [], FIRST_MONTH
    while month <= LAST_MONTH:
        months.append(month)
        month = _next_month(month)
    return months


def _protect(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {table}_of_tenant ON {table} "
        f"USING (tenant_id = {TENANT_OF_TRANSACTION}) WITH CHECK (tenant_id = {TENANT_OF_TRANSACTION})"
    )


def upgrade() -> None:
    op.create_table(
        "equity_readings",
        sa.Column("flow_id", sa.Uuid, primary_key=True),
        sa.Column("read_at", sa.DateTime(timezone=True), primary_key=True),
        sa.Column("tenant_id", sa.Uuid, nullable=False),
        sa.Column("equity", sa.Numeric, nullable=False),
        sa.ForeignKeyConstraint(["flow_id", "tenant_id"], ["flows.id", "flows.tenant_id"]),
        postgresql_partition_by="RANGE (read_at)",
    )
    _protect("equity_readings")
    for month in _months():
        partition = f"equity_readings_{month:%Y_%m}"
        op.execute(
            f"CREATE TABLE {partition} PARTITION OF equity_readings "
            f"FOR VALUES FROM ('{month.isoformat()} 00:00+00') TO ('{_next_month(month).isoformat()} 00:00+00')"
        )
        _protect(partition)
    op.execute("CREATE TABLE equity_readings_default PARTITION OF equity_readings DEFAULT")
    _protect("equity_readings_default")
    # A value read is a fact of the past: only ever added, read through the partitioned table alone.
    op.execute(f"GRANT SELECT, INSERT ON equity_readings TO {APPLICATION_ROLE}")


def downgrade() -> None:
    op.drop_table("equity_readings")

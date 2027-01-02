"""The trials of the flows on the past, with their cycles, equity and closed positions, under row level security: they
go with the trial, and nothing of them touches what the flows record.
US 317 R4.2.1, ADR le-prove-sono-entita-proprie-del-contesto-flows, ADR coda-delle-prove-nel-worker.

Revision ID: 0079
Revises: 0078
"""

import sqlalchemy as sa
from alembic import op

revision = "0079"
down_revision = "0078"
branch_labels = None
depends_on = None

APPLICATION_ROLE = "autotrading_app"
TENANT_OF_TRANSACTION = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"
TABLES = ("trials", "trial_cycles", "trial_equity", "trial_positions")


def _protect(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {table}_of_tenant ON {table} "
        f"USING (tenant_id = {TENANT_OF_TRANSACTION}) WITH CHECK (tenant_id = {TENANT_OF_TRANSACTION})"
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO {APPLICATION_ROLE}")


def _of_trial() -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(["trial_id", "tenant_id"], ["trials.id", "trials.tenant_id"], ondelete="CASCADE")


def _instant(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "trials",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("tenant_id", sa.Uuid, sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("flow_id", sa.Uuid, nullable=False),
        sa.Column("flow_name", sa.Text, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("changes", sa.JSON, nullable=False),
        _instant("since"),
        _instant("until"),
        sa.Column("capital", sa.Numeric, nullable=False),
        sa.Column("slippage_percent", sa.Numeric, nullable=False),
        sa.Column("cycle_minutes", sa.Integer, nullable=False),
        sa.Column("cycles_total", sa.Integer, nullable=False),
        sa.Column("cycles_done", sa.Integer, nullable=False),
        sa.Column("status", sa.Text, nullable=False),
        _instant("requested_at"),
        _instant("started_at", nullable=True),
        _instant("finished_at", nullable=True),
        sa.Column("error", sa.Text),
        sa.Column("notes", sa.JSON, nullable=False),
        sa.UniqueConstraint("id", "tenant_id", name="trials_of_tenant_key"),
    )
    op.create_index("trials_of_tenant_by_request", "trials", ["tenant_id", "requested_at"])
    op.create_table(
        "trial_cycles",
        sa.Column("trial_id", sa.Uuid, primary_key=True),
        sa.Column("planned_at", sa.DateTime(timezone=True), primary_key=True),
        sa.Column("tenant_id", sa.Uuid, nullable=False),
        sa.Column("outcome", sa.Text, nullable=False),
        sa.Column("decisions", sa.JSON, nullable=False),
        sa.Column("documents", sa.JSON, nullable=False),
        sa.Column("error", sa.Text),
        _of_trial(),
    )
    op.create_table(
        "trial_equity",
        sa.Column("trial_id", sa.Uuid, primary_key=True),
        sa.Column("planned_at", sa.DateTime(timezone=True), primary_key=True),
        sa.Column("tenant_id", sa.Uuid, nullable=False),
        sa.Column("allocated_capital", sa.Numeric, nullable=False),
        sa.Column("realized_pnl", sa.Numeric, nullable=False),
        sa.Column("unrealized_pnl", sa.Numeric, nullable=False),
        sa.Column("fees", sa.Numeric, nullable=False),
        sa.Column("funding", sa.Numeric, nullable=False),
        sa.Column("btc_value", sa.Numeric),
        _of_trial(),
    )
    op.create_table(
        "trial_positions",
        sa.Column("id", sa.BigInteger, sa.Identity(), primary_key=True),
        sa.Column("trial_id", sa.Uuid, nullable=False),
        sa.Column("tenant_id", sa.Uuid, nullable=False),
        sa.Column("flow_id", sa.Uuid, nullable=False),
        sa.Column("asset", sa.Text, nullable=False),
        sa.Column("side", sa.Text, nullable=False),
        sa.Column("leverage", sa.Integer, nullable=False),
        sa.Column("margin", sa.Numeric, nullable=False),
        sa.Column("open_price", sa.Numeric, nullable=False),
        _instant("opened_at"),
        _instant("opening_cycle", nullable=True),
        sa.Column("close_price", sa.Numeric, nullable=False),
        _instant("closed_at"),
        _instant("closing_cycle", nullable=True),
        sa.Column("fees", sa.Numeric, nullable=False),
        sa.Column("reason", sa.Text, nullable=False),
        sa.Column("realized_pnl", sa.Numeric),
        _of_trial(),
    )
    op.create_index("trial_positions_of_trial", "trial_positions", ["trial_id", "id"])
    for table in TABLES:
        _protect(table)


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_table(table)

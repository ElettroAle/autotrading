"""ADR-riparazione-delle-chiusure-manuali-non-attribuite: one Alembic migration of data brings the manual closings whose
executions were left without a flow back to the flow of the position they closed, recognising them from the data
alone; it sums the totals of the flows again with the statements of the repair of Bug 684 instead of a copy of them,
and its downgrade does not leave the executions without a flow again.
"""

import re

from tests.support.repair_migrations import downgrade_restores, identifiers_written, migration_naming

REPAIR = "repaired_manual_closings"
TOTALS_REPAIR = "0055_flow_closings_repair.py"
CHANGED_TABLES = ("orders", "account_fills")
TOTALS_WRITTEN = re.compile(r"(UPDATE|INSERT INTO) flow_(position_)?totals\b")

COPYING_THE_TOTALS = """
TOTALS = "INSERT INTO flow_totals (flow_id, tenant_id, realized_pnl, fees, funding) SELECT ..."
"""
REUSING_THE_TOTALS = """
FLOW_CLOSINGS_REPAIR = runpy.run_path(str(Path(__file__).with_name("0055_flow_closings_repair.py")))
TOTALS = FLOW_CLOSINGS_REPAIR["TOTALS_OF_TOUCHED_FLOWS"]
"""


def repair_migration() -> str:
    return migration_naming(REPAIR)


def writes_the_totals(source: str) -> bool:
    """Whether the migration writes its own statements on the totals of the flows."""
    return TOTALS_WRITTEN.search(source) is not None


def test_adr_riparazione_delle_chiusure_manuali_one_migration_repairs_orders_and_executions() -> None:
    source = repair_migration()

    for table in CHANGED_TABLES:
        assert re.search(rf"UPDATE {table}\b", source), table
    assert "closed_positions.reason = 'manual'" in source
    assert "account_fills.flow_id IS NULL" in source
    assert "ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY" in source
    assert "ALTER TABLE {table} FORCE ROW LEVEL SECURITY" in source


def test_adr_riparazione_delle_chiusure_manuali_the_migration_writes_no_identifier() -> None:
    assert identifiers_written(repair_migration()) == []


def test_adr_riparazione_delle_chiusure_manuali_the_totals_are_summed_with_the_repair_of_bug_684() -> None:
    source = repair_migration()

    assert TOTALS_REPAIR in source
    assert not writes_the_totals(source)


def test_adr_riparazione_delle_chiusure_manuali_a_copy_of_the_totals_is_found() -> None:
    assert writes_the_totals(COPYING_THE_TOTALS)
    assert not writes_the_totals(REUSING_THE_TOTALS)


def test_adr_riparazione_delle_chiusure_manuali_the_downgrade_does_not_undo_the_repair() -> None:
    assert not downgrade_restores(repair_migration())

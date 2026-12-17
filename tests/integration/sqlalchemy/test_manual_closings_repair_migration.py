"""ADR riparazione-delle-chiusure-manuali-non-attribuite: a position of a flow closed by hand, whose asset left the flow
before the reconciliation read the closing, left the execution of the closing without a flow and the flow waiting for
the position; the closing goes back to the flow of the closed position with its execution, and the totals of the flow
are summed again. A manual closing already attributed to a flow, and a manual order without a matching closed position,
stay as they are; a second run changes nothing (R1.6.3, R1.7.2, Bug 835).
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import Engine

from autotrading.adapters.outbound.sqlalchemy.closed_position_repository import (
    SqlAlchemyClosedPositionRepositoryAdapter,
)
from autotrading.adapters.outbound.sqlalchemy.flow_ledger import SqlAlchemyFlowLedgerAdapter
from autotrading.adapters.outbound.sqlalchemy.flow_repository import SqlAlchemyFlowRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.order_repository import SqlAlchemyOrderRepositoryAdapter
from autotrading.domain.flows.closed_position import CloseReason
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.ledger import AccountLedger, ExecutionKind, LedgerEntry
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.support.flows import a_configuration, a_flow
from tests.support.orders import a_flow_order
from tests.support.postgres import database_migrated_to
from tests.support.repaired_closings import (
    OPENED_AT,
    SIZE,
    a_closed_position,
    a_closing,
    an_account_of_a_new_tenant,
    an_execution,
    flow_of_order,
    flows_of_executions,
    summed_again,
    totals,
)

pytestmark = pytest.mark.integration

BEFORE_THE_REPAIR = "0069"
CRV_CLOSED_BY_HAND_AT = datetime(2026, 12, 16, 9, 12, 4, 218000, tzinfo=UTC)
FET_CLOSED_BY_HAND_AT = datetime(2026, 12, 16, 9, 30, 41, 507000, tzinfo=UTC)
TRX_SOLD_BY_HAND_AT = datetime(2026, 12, 16, 9, 45, 2, 61000, tzinfo=UTC)
UNATTRIBUTED = (None, ExecutionKind.UNATTRIBUTED.value)


@dataclass(frozen=True, slots=True)
class Account:
    """The account of the case of dev: the flow, its manual closings and a manual order of no flow."""

    tenant_id: TenantId
    flow: Flow
    left_without_flow_id: UUID
    attributed_id: UUID
    without_closed_position_id: UUID


def the_case_of_dev(database: Engine) -> Account:
    """CRV opened by the flow, closed by hand and taken out of the flow before the reconciliation read the closing; FET
    closed by hand while still in the flow; a manual sale of TRX no position of the flow closed."""
    tenant_id, account_id = an_account_of_a_new_tenant(database)
    flow = a_flow(tenant_id, name="Studio 14", account_id=account_id, configuration=a_configuration(assets=("FET",)))
    SqlAlchemyFlowRepositoryAdapter(database, tenant_id).add(flow)
    crv_opening, fet_opening = a_flow_order(account_id, flow.id.value), a_flow_order(account_id, flow.id.value)
    left_without_flow = a_closing(account_id, "CRV", CRV_CLOSED_BY_HAND_AT)
    attributed = a_closing(account_id, "FET", FET_CLOSED_BY_HAND_AT)
    without_closed_position = a_closing(account_id, "TRX", TRX_SOLD_BY_HAND_AT)
    recorded_orders = SqlAlchemyOrderRepositoryAdapter(database, tenant_id)
    for order in (crv_opening, fet_opening, left_without_flow, attributed, without_closed_position):
        recorded_orders.add(order)
    closed_positions = SqlAlchemyClosedPositionRepositoryAdapter(database, tenant_id)
    closed_positions.add(a_closed_position(flow, "CRV", CRV_CLOSED_BY_HAND_AT, CloseReason.MANUAL))
    closed_positions.add(a_closed_position(flow, "FET", FET_CLOSED_BY_HAND_AT, CloseReason.MANUAL))
    of_the_flow = (
        an_execution("1", crv_opening.id.value, "CRV", SIZE, OPENED_AT),
        an_execution("2", fet_opening.id.value, "FET", SIZE, OPENED_AT),
        an_execution("4", attributed.id.value, "FET", -SIZE, FET_CLOSED_BY_HAND_AT),
    )
    # With CRV out of the flow, no flow held the asset when the reconciliation read its closing.
    of_no_flow = (
        an_execution("3", left_without_flow.id.value, "CRV", -SIZE, CRV_CLOSED_BY_HAND_AT),
        an_execution("5", without_closed_position.id.value, "TRX", -SIZE, TRX_SOLD_BY_HAND_AT),
    )
    entries = (
        *(LedgerEntry(execution, flow.id, ExecutionKind.FLOW_ORDER, platform_order=True) for execution in of_the_flow),
        *(LedgerEntry(execution, None, ExecutionKind.UNATTRIBUTED, platform_order=True) for execution in of_no_flow),
    )
    ledger = SqlAlchemyFlowLedgerAdapter(database, tenant_id)
    ledger.record(account_id, AccountLedger(entries, ()), TRX_SOLD_BY_HAND_AT + timedelta(minutes=1))
    return Account(tenant_id, flow, left_without_flow.id.value, attributed.id.value, without_closed_position.id.value)


def assert_repaired(database: Engine, case: Account) -> None:
    flow, of_the_flow = case.flow, (case.flow.id.value, ExecutionKind.FLOW_ORDER.value)
    assert flow_of_order(database, case.tenant_id, case.left_without_flow_id) == flow.id.value
    assert flows_of_executions(database, case.tenant_id, case.left_without_flow_id) == [of_the_flow]
    assert totals(database, flow).expected("CRV") == 0
    assert totals(database, flow).realized_pnl == Decimal("-1.2")
    assert totals(database, flow).fees == Decimal("0.2")
    assert summed_again(database, flow)


def test_a_manual_closing_left_without_a_flow_goes_back_to_the_flow_of_the_closed_position(tmp_path: Path) -> None:
    with database_migrated_to(tmp_path, BEFORE_THE_REPAIR) as (database, migrate_the_rest):
        case = the_case_of_dev(database)
        assert totals(database, case.flow).expected("CRV") == SIZE

        migrate_the_rest()

        assert_repaired(database, case)


def test_a_manual_closing_already_attributed_to_its_flow_stays_as_it_is(tmp_path: Path) -> None:
    with database_migrated_to(tmp_path, BEFORE_THE_REPAIR) as (database, migrate_the_rest):
        case = the_case_of_dev(database)

        migrate_the_rest()

        assert flow_of_order(database, case.tenant_id, case.attributed_id) is None
        assert flows_of_executions(database, case.tenant_id, case.attributed_id) == [
            (case.flow.id.value, ExecutionKind.FLOW_ORDER.value)
        ]
        assert totals(database, case.flow).expected("FET") == 0


def test_a_manual_order_without_a_matching_closed_position_stays_without_a_flow(tmp_path: Path) -> None:
    with database_migrated_to(tmp_path, BEFORE_THE_REPAIR) as (database, migrate_the_rest):
        case = the_case_of_dev(database)

        migrate_the_rest()

        assert flow_of_order(database, case.tenant_id, case.without_closed_position_id) is None
        assert flows_of_executions(database, case.tenant_id, case.without_closed_position_id) == [UNATTRIBUTED]
        assert "TRX" not in totals(database, case.flow).positions


def test_a_second_run_of_the_repair_changes_nothing(tmp_path: Path) -> None:
    with database_migrated_to(tmp_path, BEFORE_THE_REPAIR) as (database, migrate_the_rest):
        case = the_case_of_dev(database)

        migrate_the_rest(again_from=BEFORE_THE_REPAIR)

        assert_repaired(database, case)

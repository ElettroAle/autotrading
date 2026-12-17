"""ADR riparazione-delle-chiusure-attribuite-a-un-altro-flusso: the closing of a stopped flow, recorded without its flow
and whose executions the ledger gave to the flow that took its asset, goes back to the flow it closed with its
executions, and the totals of both flows are summed again; a manual command from the dashboard stays without a flow
and with the flow that holds the asset; a second run changes nothing (R1.6.3, Bug 684).
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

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

BEFORE_THE_REPAIR = "0054"
STOPPED_AT = datetime(2026, 11, 21, 13, 41, 53, 640000, tzinfo=UTC)
CLOSED_BY_HAND_AT = datetime(2026, 11, 21, 15, 2, 7, 310000, tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class Account:
    """The account of the case of dev: the stopped flow, the flow that took its asset, and their orders."""

    tenant_id: TenantId
    account_id: UUID
    stopped: Flow
    receiving: Flow
    closing_id: UUID
    manual_id: UUID


def the_case_of_dev(database: Engine) -> Account:
    """Stop of the flow with BTC open, BTC passed to another flow, the closing read by that flow's cycle; then a manual
    closing from the dashboard of the ETH of the other flow."""
    tenant_id, account_id = an_account_of_a_new_tenant(database)
    flows = SqlAlchemyFlowRepositoryAdapter(database, tenant_id)
    stopped = a_flow(tenant_id, name="BTC #1", account_id=account_id)
    receiving = a_flow(
        tenant_id, name="ETH + SOL #1", account_id=account_id, configuration=a_configuration(assets=("ETH", "BTC"))
    )
    flows.add(stopped)
    flows.add(receiving)
    opening, closing = a_flow_order(account_id, stopped.id.value), a_closing(account_id, "BTC", STOPPED_AT)
    manual = a_closing(account_id, "ETH", CLOSED_BY_HAND_AT)
    recorded_orders = SqlAlchemyOrderRepositoryAdapter(database, tenant_id)
    for order in (opening, closing, manual):
        recorded_orders.add(order)
    closed_positions = SqlAlchemyClosedPositionRepositoryAdapter(database, tenant_id)
    closed_positions.add(a_closed_position(stopped, "BTC", STOPPED_AT, CloseReason.FLOW_STOP))
    closed_positions.add(a_closed_position(receiving, "ETH", CLOSED_BY_HAND_AT, CloseReason.MANUAL))
    half = SIZE / 2
    executions = (
        (an_execution("1", opening.id.value, "BTC", SIZE, OPENED_AT), stopped),
        # The cycle of the flow that took BTC read the closing first, and gave it to that flow.
        (an_execution("2", closing.id.value, "BTC", -half, STOPPED_AT), receiving),
        (an_execution("3", closing.id.value, "BTC", -half, STOPPED_AT), receiving),
        (an_execution("4", uuid4(), "ETH", SIZE, OPENED_AT), receiving),
        (an_execution("5", manual.id.value, "ETH", -SIZE, CLOSED_BY_HAND_AT), receiving),
    )
    entries = tuple(
        LedgerEntry(execution, owner.id, ExecutionKind.FLOW_ORDER, platform_order=True)
        for execution, owner in executions
    )
    ledger = SqlAlchemyFlowLedgerAdapter(database, tenant_id)
    ledger.record(account_id, AccountLedger(entries, ()), CLOSED_BY_HAND_AT + timedelta(minutes=1))
    return Account(tenant_id, account_id, stopped, receiving, closing.id.value, manual.id.value)


def assert_repaired(database: Engine, case: Account) -> None:
    stopped, receiving = case.stopped, case.receiving
    assert flow_of_order(database, case.tenant_id, case.closing_id) == stopped.id.value
    assert flows_of_executions(database, case.tenant_id, case.closing_id) == [
        (stopped.id.value, ExecutionKind.FLOW_ORDER.value),
        (stopped.id.value, ExecutionKind.FLOW_ORDER.value),
    ]
    assert totals(database, stopped).expected("BTC") == 0
    assert totals(database, receiving).expected("BTC") == 0
    assert summed_again(database, stopped)
    assert summed_again(database, receiving)


def test_the_closing_of_a_stopped_flow_goes_back_to_it_with_its_executions(tmp_path: Path) -> None:
    with database_migrated_to(tmp_path, BEFORE_THE_REPAIR) as (database, migrate_the_rest):
        case = the_case_of_dev(database)
        assert totals(database, case.receiving).expected("BTC") == -SIZE

        migrate_the_rest()

        assert_repaired(database, case)
        assert totals(database, case.stopped).realized_pnl == Decimal("-1.2")
        assert totals(database, case.receiving).realized_pnl == Decimal("-0.6")


def test_a_manual_closing_from_the_dashboard_stays_with_the_flow_holding_the_asset(tmp_path: Path) -> None:
    with database_migrated_to(tmp_path, BEFORE_THE_REPAIR) as (database, migrate_the_rest):
        case = the_case_of_dev(database)

        migrate_the_rest()

        assert flow_of_order(database, case.tenant_id, case.manual_id) is None
        assert flows_of_executions(database, case.tenant_id, case.manual_id) == [
            (case.receiving.id.value, ExecutionKind.FLOW_ORDER.value)
        ]
        assert totals(database, case.receiving).expected("ETH") == 0


def test_a_second_run_of_the_repair_changes_nothing(tmp_path: Path) -> None:
    with database_migrated_to(tmp_path, BEFORE_THE_REPAIR) as (database, migrate_the_rest):
        case = the_case_of_dev(database)

        migrate_the_rest(again_from=BEFORE_THE_REPAIR)

        assert_repaired(database, case)
        assert totals(database, case.stopped).realized_pnl == Decimal("-1.2")

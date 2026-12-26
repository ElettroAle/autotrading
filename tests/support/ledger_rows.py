"""Rows of the ledger of an account as a test records them: executions and funding payments of a flow, or of none."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.ledger import (
    AccountLedger,
    Execution,
    ExecutionKind,
    FundingEntry,
    FundingPayment,
    LedgerEntry,
)
from tests.support.platform import Platform

NOON = datetime(2026, 11, 12, 12, 0, tzinfo=UTC)


def an_execution(fill_id: str, size: Decimal, executed_at: datetime, asset: str = "BTC") -> Execution:
    return Execution(
        fill_id,
        f"o-{fill_id}",
        None,
        asset,
        size,
        Decimal("100.50"),
        Decimal("0.10"),
        Decimal("3.00"),
        Decimal(0),
        False,
        executed_at,
    )


def record(
    platform: Platform,
    account_id: UUID,
    flow_id: FlowId | None,
    *executions: Execution,
    funding: tuple[FundingPayment, ...] = (),
) -> None:
    kind = ExecutionKind.UNATTRIBUTED if flow_id is None else ExecutionKind.FLOW_ORDER
    entries = tuple(LedgerEntry(execution, flow_id, kind) for execution in executions)
    payments = tuple(FundingEntry(payment, flow_id) for payment in funding)
    platform.ledger.record(account_id, AccountLedger(entries, payments), NOON)

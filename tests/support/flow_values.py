"""What a flow of the tests is worth now and what its cycles recorded (ADR
periodo-chiuso-sul-valore-attuale-del-flusso)."""

from collections.abc import Iterable
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from autotrading.domain.flows.capital_change import CapitalChange
from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.ledger import FlowTotals
from tests.fakes.equity_snapshots import InMemoryEquitySnapshotRepositoryAdapter

if TYPE_CHECKING:
    from tests.support.platform import Platform

ZERO = Decimal(0)


def totals_worth(flow: Flow, value: Decimal, changes: Iterable[CapitalChange] = ()) -> FlowTotals:
    """The totals of the ledger that make the flow worth the value now: its capital, the PnL realized and no position
    open, less the profits cashed out with the changes of its capital."""
    capital = flow.configuration.allocated_capital or ZERO
    cashed = sum((change.cashed_profit for change in changes), ZERO)
    return FlowTotals(flow.id, value - capital + cashed)


def worth_now(platform: Platform, flow: Flow, value: Decimal) -> None:
    """The flow of the platform is worth the value now."""
    changes = platform.flows.capital_changes.get(flow.id, [])
    platform.ledger.totals[flow.id] = totals_worth(flow, value, changes)


def recorded_at(platform: Platform, flow: Flow, planned_at: datetime, equity: Decimal) -> None:
    """The equity the cycle planned at the instant recorded, all of it as capital allocated."""
    snapshot = EquitySnapshot(flow.id.value, planned_at, equity, ZERO, ZERO, ZERO, ZERO)
    InMemoryEquitySnapshotRepositoryAdapter(platform.equity_snapshots, flow.tenant_id).record(snapshot)

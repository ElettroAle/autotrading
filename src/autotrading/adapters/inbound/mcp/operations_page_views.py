"""What the reading of the operations of a flow gives back: the rows of the ledger and the totals of the filter, with
the fields and texts of the API (ADR 0074, ADR 0080)."""

from dataclasses import dataclass

from autotrading.adapters.inbound.mcp.formats import amount_text, instant_text, optional_amount
from autotrading.application.flows.operations_cursor import cursor_text
from autotrading.domain.flows.operations import Operation, OperationsReport, OperationsTotals


@dataclass(frozen=True)
class OperationView:
    """A row of the ledger: an execution has side, size and price; a funding payment has the amount paid, positive when
    received. `flow` is the name of the flow of the row."""

    occurred_at: str
    flow: str | None
    asset: str
    kind: str
    side: str | None
    size: str | None
    price: str | None
    fee: str
    realized_pnl: str
    funding: str

    @classmethod
    def of(cls, operation: Operation) -> OperationView:
        size = operation.size
        return cls(
            occurred_at=instant_text(operation.occurred_at),
            flow=operation.flow,
            asset=operation.asset,
            kind=operation.kind,
            side=operation.side,
            size=None if size is None else amount_text(abs(size)),
            price=optional_amount(operation.price),
            fee=amount_text(operation.fee),
            realized_pnl=amount_text(operation.realized_pnl),
            funding=amount_text(operation.funding),
        )


@dataclass(frozen=True)
class OperationsTotalsView:
    """The totals of every row of the filter, not only of the page (ADR 0080)."""

    count: int
    realized_pnl: str
    fees: str
    funding: str

    @classmethod
    def of(cls, totals: OperationsTotals) -> OperationsTotalsView:
        return cls(
            count=totals.count,
            realized_pnl=amount_text(totals.realized_pnl),
            fees=amount_text(totals.fees),
            funding=amount_text(totals.funding),
        )


@dataclass(frozen=True)
class OperationsPageView:
    """At most 50 rows, newest first; `next` is the `after` of the following page, null on the last one."""

    operations: list[OperationView]
    next: str | None
    totals: OperationsTotalsView

    @classmethod
    def of(cls, report: OperationsReport) -> OperationsPageView:
        page = report.page
        return cls(
            operations=[OperationView.of(operation) for operation in page.operations],
            next=None if page.next is None else cursor_text(page.next),
            totals=OperationsTotalsView.of(report.totals),
        )

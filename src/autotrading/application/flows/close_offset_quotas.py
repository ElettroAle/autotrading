from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from autotrading.application.flows.ports import FlowLedgerPort, FlowRepositoryPort
from autotrading.application.flows.quota_book import recorded_quota_book
from autotrading.application.flows.record_account_executions import RecordAccountExecutionsUseCase
from autotrading.domain.flows.ledger import AccountLedger, OffsetClosing

ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class OffsetQuotasClosing:
    """What closing quotas that cancel each other out gave: the quantity closed on each side and the PnL of all."""

    order_id: UUID
    size: Decimal
    realized_pnl: Decimal
    executed_at: datetime


class CloseOffsetQuotasUseCase:
    """The closing of the account on an asset whose quotas cancel each other out: the exchange shows no position, so
    nothing is sent and each quota closes in the ledger at the market price (R1.1.10, ADR
    comandi-liquidazione-e-riconciliazione-sulle-quote).
    """

    def __init__(
        self,
        flows: FlowRepositoryPort,
        recording: RecordAccountExecutionsUseCase,
        ledger: FlowLedgerPort,
        clock: Callable[[], datetime],
    ) -> None:
        self._flows = flows
        self._recording = recording
        self._ledger = ledger
        self._clock = clock

    def execute(self, account_id: UUID, asset: str, fraction: Decimal, price: Decimal) -> OffsetQuotasClosing | None:
        """None without quotas that cancel each other out on the asset."""
        flows = tuple(flow for flow in self._flows.list() if flow.belongs_to(account_id))
        book = recorded_quota_book(flows, self._recording, self._ledger, (account_id, asset))
        if book is None or not book.held_on(asset) or book.net_of(asset) != ZERO:
            return None
        closing = OffsetClosing(asset, fraction, price, uuid4(), self._clock())
        ledger = AccountLedger.offsetting(book, closing, self._ledger.quotas_of(account_id))
        recorded = self._ledger.record(account_id, ledger, self._ledger.cursor(account_id) or closing.at)
        sizes = (entry.execution.size for entry in recorded.entries)
        return OffsetQuotasClosing(
            closing.order_id,
            sum((size for size in sizes if size > ZERO), ZERO),
            sum((entry.flow_pnl for entry in recorded.entries), ZERO),
            closing.at,
        )

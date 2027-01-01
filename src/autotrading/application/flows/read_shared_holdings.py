from collections.abc import Iterable
from decimal import Decimal
from uuid import UUID

from autotrading.application.flows.ports import ExchangePositionPort, FlowLedgerPort, FlowRepositoryPort
from autotrading.application.flows.quota_book import held_quota_book
from autotrading.domain.flows.account_activity import AccountPosition
from autotrading.domain.flows.asset_quota import SharedHolding
from autotrading.domain.flows.trade_side import TradeSide

ZERO = Decimal(0)


class ReadSharedHoldingsUseCase:
    """The assets the flows of an account share, with the quota of each flow, as recorded: nothing is read from the
    exchange beyond the positions given (R1.1.10, ADR quote-leggibili-da-dashboard-api-e-mcp).
    """

    def __init__(self, flows: FlowRepositoryPort, ledger: FlowLedgerPort) -> None:
        self._flows = flows
        self._ledger = ledger

    def execute(self, account_id: UUID, positions: Iterable[ExchangePositionPort]) -> tuple[SharedHolding, ...]:
        flows = tuple(self._flows.list())
        held = tuple(_position_of(position) for position in positions)
        book = held_quota_book(flows, self._ledger, account_id, held)
        return book.holdings({flow.id: flow.name.value for flow in flows})


def _position_of(position: ExchangePositionPort) -> AccountPosition:
    """The position as the quotas born from it read it: no money of the account is needed here."""
    return AccountPosition(
        position.coin,
        TradeSide(position.side),
        position.size,
        ZERO,
        ZERO,
        position.leverage,
        position.entry_price,
        position.mark_price,
    )

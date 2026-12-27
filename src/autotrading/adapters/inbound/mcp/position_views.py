"""What the position tool gives back: the outcome of the order as the exchange gave it (ADR 0023)."""

from dataclasses import dataclass

from autotrading.adapters.inbound.mcp.formats import optional_instant, optional_text
from autotrading.domain.orders.order_outcome import OrderOutcome


@dataclass(frozen=True)
class OrderOutcomeView:
    """The outcome of an order with the fields and texts of the API: what the exchange executed, or why it refused, in
    `reason` and in its own words in `exchange_message` (R0.3.3)."""

    order_id: str
    status: str
    coin: str
    filled_size: str | None
    average_price: str | None
    fee: str | None
    realized_pnl: str | None
    executed_at: str | None
    reason: str | None
    exchange_message: str | None
    # Only for a close: whether it takes the whole position (R5.4.1, ADR chiusura-parziale-in-percentuale).
    whole_position: bool | None = None

    @classmethod
    def of(cls, outcome: OrderOutcome) -> OrderOutcomeView:
        return cls(
            order_id=str(outcome.order_id),
            status=outcome.status.value,
            coin=outcome.coin,
            filled_size=optional_text(outcome.filled_size),
            average_price=optional_text(outcome.average_price),
            fee=optional_text(outcome.fee),
            realized_pnl=optional_text(outcome.realized_pnl),
            executed_at=optional_instant(outcome.executed_at),
            reason=None if outcome.reason is None else outcome.reason.value,
            exchange_message=outcome.exchange_message,
            whole_position=outcome.whole_position,
        )

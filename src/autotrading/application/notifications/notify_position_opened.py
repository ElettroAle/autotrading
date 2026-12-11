from decimal import Decimal
from uuid import UUID

from autotrading.application.notifications.notify_flow_event import NotifyFlowEventUseCase
from autotrading.domain.notifications.notification import Amount, Notification, NotificationLine, execution_lines


def lines_of(shares: tuple[Decimal, Decimal, Decimal] | None, currency: str) -> tuple[NotificationLine, ...]:
    """The lines that tell how an order sent at limit was executed, from its average price and the sizes executed at
    limit and at the market price, in this order; none for an order sent at the market price."""
    if shares is None:
        return ()
    average_price, limit_size, market_size = shares
    return execution_lines(Amount(average_price, currency), limit_size, market_size)


class NotifyPositionOpenedUseCase:
    """Tells the user a flow opened a position, its value in the currency the exchange settles in (R1.8.2) and, for an
    order sent at limit, its average price and what was executed at limit and at the market price (R1.5.6).
    """

    def __init__(self, notifier: NotifyFlowEventUseCase, currency: str) -> None:
        self._notifier = notifier
        self._currency = currency

    def execute(  # noqa: PLR0913, PLR0917 - the signature of the port
        self,
        flow_id: UUID,
        flow_name: str,
        asset: str,
        direction: str,
        leverage: int,
        value: Decimal,
        shares: tuple[Decimal, Decimal, Decimal] | None = None,
    ) -> None:
        amount = Amount(value, self._currency)
        execution = lines_of(shares, self._currency)
        self._notifier.execute(
            Notification.position_opened(flow_id, flow_name, asset, direction, leverage, amount, execution)
        )

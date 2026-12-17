from uuid import UUID

from autotrading.application.orders.follow_waiting_orders import (
    FollowWaitingOrdersCommand,
    FollowWaitingOrdersUseCase,
)


class FollowAccountWaitingOrdersUseCase:
    """Follows the orders at limit waiting on an account between the cycles and tells whether it had any: an account
    that had some is reconciled at once, so what they executed enters the ledger in the same round (R1.5.6, ADR
    ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti).
    """

    def __init__(self, orders: FollowWaitingOrdersUseCase) -> None:
        self._orders = orders

    def execute(self, account_id: UUID) -> bool:
        return self._orders.execute(FollowWaitingOrdersCommand(account_id=account_id)) > 0

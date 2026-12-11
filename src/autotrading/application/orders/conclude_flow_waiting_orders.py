from uuid import UUID

from autotrading.application.orders.follow_waiting_orders import (
    FollowWaitingOrdersCommand,
    FollowWaitingOrdersUseCase,
    WaitingEnd,
)


class ConcludeFlowWaitingOrdersUseCase:
    """Concludes the orders at limit of a flow still waiting on the exchange as at their expiry, before its cycle reads
    anything: each is cancelled and what is left of it goes to the market (R1.5.6, ADR
    ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti).
    """

    def __init__(self, orders: FollowWaitingOrdersUseCase) -> None:
        self._orders = orders

    def execute(self, flow_id: UUID) -> None:
        self._orders.execute(FollowWaitingOrdersCommand(flow_id=flow_id, end=WaitingEnd.AT_MARKET))

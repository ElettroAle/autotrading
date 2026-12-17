from uuid import UUID

from autotrading.application.orders.follow_waiting_orders import (
    FollowWaitingOrdersCommand,
    FollowWaitingOrdersUseCase,
    WaitingEnd,
)


class CancelFlowWaitingOrdersUseCase:
    """Cancels the orders at limit of a flow still waiting on the exchange when the flow stops, with nothing sent to
    the market for what is left: what they executed is a position of the flow (R1.5.6, ADR
    ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti).
    """

    def __init__(self, orders: FollowWaitingOrdersUseCase) -> None:
        self._orders = orders

    def execute(self, flow_id: UUID) -> None:
        self._orders.execute(FollowWaitingOrdersCommand(flow_id=flow_id, end=WaitingEnd.CANCELLED))

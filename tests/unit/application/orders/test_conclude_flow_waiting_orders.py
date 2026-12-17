"""What the flows ask of the orders at limit still waiting, each a use case of the orders context bound to a port of
the flows (ADR ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti)."""

from typing import cast
from uuid import uuid4

from autotrading.application.orders.conclude_flow_waiting_orders import ConcludeFlowWaitingOrdersUseCase
from autotrading.application.orders.follow_waiting_orders import (
    FollowWaitingOrdersCommand,
    FollowWaitingOrdersUseCase,
    WaitingEnd,
)


class Followed:
    """Takes the place of the following of the waiting orders: the runs asked, and how many orders each found."""

    def __init__(self, found: int = 0) -> None:
        self.asked: list[FollowWaitingOrdersCommand] = []
        self._found = found

    def execute(self, command: FollowWaitingOrdersCommand) -> int:
        self.asked.append(command)
        return self._found


def following(followed: Followed) -> FollowWaitingOrdersUseCase:
    return cast("FollowWaitingOrdersUseCase", followed)


def test_the_orders_of_the_flow_are_concluded_with_the_rest_sent_to_the_market() -> None:
    followed, flow_id = Followed(), uuid4()

    ConcludeFlowWaitingOrdersUseCase(following(followed)).execute(flow_id)

    assert followed.asked == [FollowWaitingOrdersCommand(flow_id=flow_id, end=WaitingEnd.AT_MARKET)]

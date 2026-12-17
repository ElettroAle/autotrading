"""What the flows ask of the orders at limit still waiting, each a use case of the orders context bound to a port of
the flows (ADR ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti)."""

from typing import cast
from uuid import uuid4

from autotrading.application.orders.follow_account_waiting_orders import FollowAccountWaitingOrdersUseCase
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


def test_the_orders_of_the_account_are_followed_until_they_are_due() -> None:
    followed, account_id = Followed(found=2), uuid4()

    had_orders = FollowAccountWaitingOrdersUseCase(following(followed)).execute(account_id)

    assert had_orders
    assert followed.asked == [FollowWaitingOrdersCommand(account_id=account_id, end=WaitingEnd.WHEN_DUE)]


def test_an_account_with_nothing_waiting_is_told_so() -> None:
    assert not FollowAccountWaitingOrdersUseCase(following(Followed())).execute(uuid4())

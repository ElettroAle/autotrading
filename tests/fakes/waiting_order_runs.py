"""Fake of who ends and follows the orders at limit still waiting: it keeps what was asked of it, in order."""

from collections.abc import Callable
from uuid import UUID

from autotrading.application.flows.errors import FlowExchangeUnavailableError
from autotrading.application.orders.errors import OrderWorkerUnavailableError
from autotrading.application.orders.follow_waiting_orders import (
    FollowWaitingOrdersCommand,
    FollowWaitingOrdersUseCase,
    WaitingEnd,
)
from autotrading.domain.errors import AutotradingError


class FakeWaitingOrdersAdapter:
    """Every run asked, with what it named; a list shared with other fakes keeps the order of the events."""

    def __init__(self, events: list[str] | None = None, run: str = "annulla") -> None:
        # What the fake does for the flows that ask it: it cancels, unless a test makes it conclude.
        self._run = run
        self.asked: list[tuple[str, UUID, str | None]] = []
        self.events: list[str] = [] if events is None else events

    def execute(self, flow_id: UUID) -> None:
        self._ask(self._run, flow_id)

    def cancel_on(self, account_id: UUID, asset: str) -> None:
        self._ask("annulla", account_id, asset)

    def _ask(self, run: str, owner: UUID, asset: str | None = None) -> None:
        self.asked.append((run, owner, asset))
        self.events.append(f"ordini in attesa: {run}")


class FakeAccountWaitingOrdersAdapter:
    """Who follows the orders waiting on an account between the cycles: the accounts asked, and those with orders."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, UUID, str | None]] = []
        self.with_orders: set[UUID] = set()

    def execute(self, account_id: UUID) -> bool:
        self.asked.append(("segui", account_id, None))
        return account_id in self.with_orders


class FakeWorkerWaitingOrdersAdapter:
    """The worker reached in process instead of over HTTP: the same use case the worker runs, for the same tenant."""

    def __init__(self, worker: Callable[[], FollowWaitingOrdersUseCase]) -> None:
        self._worker = worker
        self.reachable = True

    def execute(self, flow_id: UUID) -> None:
        self._end(FollowWaitingOrdersCommand(flow_id=flow_id, end=WaitingEnd.CANCELLED), FlowExchangeUnavailableError)

    def cancel_on(self, account_id: UUID, asset: str) -> None:
        command = FollowWaitingOrdersCommand(account_id=account_id, asset=asset, end=WaitingEnd.CANCELLED)
        self._end(command, OrderWorkerUnavailableError)

    def _end(self, command: FollowWaitingOrdersCommand, unavailable: Callable[[], AutotradingError]) -> None:
        if not self.reachable:
            raise unavailable()
        self._worker().execute(command)

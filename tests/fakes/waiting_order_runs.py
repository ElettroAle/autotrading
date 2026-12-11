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

    def __init__(self, events: list[str] | None = None) -> None:
        self.asked: list[tuple[str, UUID, str | None]] = []
        self.events: list[str] = [] if events is None else events
        # The accounts with orders waiting, as a check between the cycles finds them.
        self.with_orders: set[UUID] = set()

    def conclude(self, flow_id: UUID) -> None:
        self._ask("concludi", flow_id)

    def cancel(self, flow_id: UUID) -> None:
        self._ask("annulla", flow_id)

    def cancel_on(self, account_id: UUID, asset: str) -> None:
        self._ask("annulla", account_id, asset)

    def follow(self, account_id: UUID) -> bool:
        self._ask("segui", account_id)
        return account_id in self.with_orders

    def _ask(self, run: str, owner: UUID, asset: str | None = None) -> None:
        self.asked.append((run, owner, asset))
        self.events.append(f"ordini in attesa: {run}")


class FakeWorkerWaitingOrdersAdapter:
    """The worker reached in process instead of over HTTP: the same use case the worker runs, for the same tenant."""

    def __init__(self, worker: Callable[[], FollowWaitingOrdersUseCase]) -> None:
        self._worker = worker
        self.reachable = True

    def conclude(self, flow_id: UUID) -> None:
        self._end(FollowWaitingOrdersCommand(flow_id=flow_id, end=WaitingEnd.AT_MARKET), FlowExchangeUnavailableError)

    def cancel(self, flow_id: UUID) -> None:
        self._end(FollowWaitingOrdersCommand(flow_id=flow_id, end=WaitingEnd.CANCELLED), FlowExchangeUnavailableError)

    def cancel_on(self, account_id: UUID, asset: str) -> None:
        command = FollowWaitingOrdersCommand(account_id=account_id, asset=asset, end=WaitingEnd.CANCELLED)
        self._end(command, OrderWorkerUnavailableError)

    def _end(self, command: FollowWaitingOrdersCommand, unavailable: Callable[[], AutotradingError]) -> None:
        if not self.reachable:
            raise unavailable()
        self._worker().execute(command)

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from autotrading.application.orders.ports import (
    FlowClosingRecorderPort,
    OrderRejectedNoticePort,
    PositionOpenedNoticePort,
)
from autotrading.domain.orders.client_order_id import ClientOrderId
from autotrading.domain.orders.execution_shares import ExecutionShares
from autotrading.domain.orders.order import Order


@dataclass(frozen=True, slots=True)
class FollowFlowOrdersCommand:
    flow_id: UUID
    flow_name: str
    cycle: datetime
    orders: tuple[Order, ...]
    # The closings of the positions the exchange would not protect with a stop loss (R3.1.2).
    unprotected: frozenset[ClientOrderId] = frozenset()
    # The assets whose closing reverses the position (R1.4.10).
    reversals: frozenset[str] = frozenset()
    # How each order sent at limit was executed, at limit and at the market price (R1.5.6).
    shares: Mapping[ClientOrderId, ExecutionShares] = field(default_factory=lambda: frozendict({}))
    # The closings that took only a part of their position, which stays open (R5.4.1).
    partial: frozenset[ClientOrderId] = frozenset()
    # The assets whose closing follows their exit from the automatic universe of the flow (R7.2.4).
    universe_exits: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class FlowOrderFollowers:
    """Who hears what an order of a cycle left behind: a refusal, an opening, a closing."""

    rejections: OrderRejectedNoticePort
    openings: PositionOpenedNoticePort
    closings: FlowClosingRecorderPort


class FollowFlowOrdersUseCase:
    """Tells what each order of a cycle of the flow left behind: a refusal, an opening or a closing (R1.7.2, R1.8.2).

    An order without an outcome tells nothing: the reconciliation finds what the exchange did with it (R1.6.2). A
    closing of a part of the position closes no position: the rest stays open with its exit plan, and the PnL of the
    part reaches the flow through its ledger (R5.4.1, ADR 0063).
    """

    def __init__(self, followers: FlowOrderFollowers) -> None:
        self._followers = followers

    def execute(self, command: FollowFlowOrdersCommand) -> None:
        for order in command.orders:
            self._follow(command, order)

    def _follow(self, command: FollowFlowOrdersCommand, order: Order) -> None:
        if order.rejection is not None:
            self._followers.rejections.execute(command.flow_id, command.flow_name, order.rejection.exchange_message)
            return
        execution = order.flow_execution
        if execution is None:
            return
        market_order = order.request.market_order
        if order.id in command.partial:
            return
        if market_order.closes:
            self._followers.closings.execute(
                command.flow_id,
                command.cycle,
                market_order.coin,
                execution,
                unprotected=order.id in command.unprotected,
                reversing=market_order.coin in command.reversals,
                shares=_told_shares(command, order),
                universe_exit=market_order.coin in command.universe_exits,
            )
            return
        self._followers.openings.execute(
            command.flow_id,
            command.flow_name,
            market_order.coin,
            market_order.direction.value,
            order.request.leverage,
            execution.value,
            _told_shares(command, order),
        )


def _told_shares(command: FollowFlowOrdersCommand, order: Order) -> tuple[Decimal, Decimal, Decimal] | None:
    """The shares of the order in the form they have outside this context: the followers know no type of it."""
    shares = command.shares.get(order.id)
    if shares is None:
        return None
    return shares.parts()

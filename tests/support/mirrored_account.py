"""The account of a flow as the exchange shows it after every order a scenario sends: its executions, its positions and
its balance, so the reconciliations of the cycles read what the orders did (R1.4.10, Bug 782).
"""

from decimal import Decimal

from autotrading.domain.flows.account_activity import AccountPosition
from autotrading.domain.flows.ledger import Execution as LedgerExecution
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.execution import Execution
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.trading_access import TradingAccess
from tests.support.activity import an_activity
from tests.support.flow_cycles import BALANCE, FlowCycles


class MirroredAccount:
    """The account of the flow of the scenario, kept by the orders sent to the exchange at one mark price."""

    def __init__(self, flow_cycles: FlowCycles, mark_price: Decimal) -> None:
        self.flow_cycles = flow_cycles
        self.mark_price = mark_price
        self.flow = ""
        self.balance = BALANCE
        flow_cycles.platform.order_exchange.observers.append(self.followed)

    @property
    def address(self) -> str:
        return self.flow_cycles.credentials_of(self.flow).value("account_address")

    def follow(self, flow: str) -> None:
        """The account of the flow, before any order: its balance, all of it available."""
        self.flow = flow
        self.flow_cycles.platform.activity_reader.activities[self.address] = an_activity(
            balance=self.balance, available_margin=self.balance
        )

    def mark_at(self, price: Decimal) -> None:
        """The account as the exchange shows it once the mark price of its positions is the one given."""
        self.mark_price = price
        if self.flow:
            self._show(self.address)

    def held(self, asset: str) -> HeldPosition | None:
        return self.flow_cycles.platform.order_exchange.positions.get((self.address, asset))

    def followed(self, access: TradingAccess, order: MarketOrder | LimitOrder, execution: Execution) -> None:
        """What the exchange shows of the address after the order, at the market price or taken from the book: its
        execution, its positions and its balance.
        """
        platform = self.flow_cycles.platform
        flow = self.flow_cycles.flow(self.flow)
        address = access.value("account_address")
        platform.platform_orders.add(order.id.value, flow.assigned_account_id, flow.id)
        signed = execution.filled_size if order.is_buy else -execution.filled_size
        fill = LedgerExecution(
            fill_id=str(order.id.value),
            exchange_order_id=str(order.id.value),
            order_id=order.id.value,
            asset=order.coin,
            size=signed,
            price=execution.average_price,
            fee=execution.fee,
            realized_pnl=execution.realized_pnl,
            start_position=Decimal(0),
            liquidation=False,
            executed_at=execution.executed_at,
        )
        platform.activity_reader.executions.setdefault(address, []).append(fill)
        self.balance += execution.realized_pnl - execution.fee
        self._show(address)

    def _show(self, address: str) -> None:
        platform = self.flow_cycles.platform
        positions = tuple(
            self._shown(held) for (holder, _), held in platform.order_exchange.positions.items() if holder == address
        )
        platform.activity_reader.activities[address] = an_activity(
            balance=self.balance, available_margin=self.balance, positions=positions
        )

    def _shown(self, held: HeldPosition) -> AccountPosition:
        side = TradeSide.LONG if held.direction is Direction.LONG else TradeSide.SHORT
        margin = held.size * held.entry_price / held.leverage
        return AccountPosition(
            held.coin, side, held.size, margin, Decimal(0), held.leverage, held.entry_price, self.mark_price
        )

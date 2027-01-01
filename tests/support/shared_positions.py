"""The flows of one account trading through the order use cases of the platform, and what the exchange shows of the
account after every order: its executions and its one net position per asset (R1.1.10).
"""

from decimal import Decimal

from autotrading.application.orders.execute_flow_orders import ExecuteFlowOrdersCommand
from autotrading.domain.flows.account_activity import AccountPosition
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.ledger import Execution as LedgerExecution
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.execution import Execution
from autotrading.domain.orders.flow_order import FlowClosing, FlowOpening, FlowOrder
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.market import Market
from autotrading.domain.orders.market_order import MarketOrder
from autotrading.domain.orders.protection_request import ProtectionRequest
from autotrading.domain.orders.trading_access import TradingAccess
from tests.support.activity import an_activity
from tests.support.platform import STARTED_AT, Platform
from tests.support.simulated_trading_steps import flow_orders

ASSET = "SOL"
PRICE = Decimal(100)
WITH_STOP = ProtectionRequest(None, None, Decimal(5), None)
WITHOUT_STOP = ProtectionRequest(None, None, Decimal(0), None)


class SharedPositions:
    def __init__(self, platform: Platform) -> None:
        self.platform = platform
        self.platform.order_exchange.markets[ASSET] = Market(ASSET, 20, 2, PRICE, Decimal(10))
        self.platform.order_exchange.realized_on_close = None
        self.platform.order_exchange.observers.append(self._followed)

    def opens(self, flow: Flow, value: Decimal, protection: ProtectionRequest = WITH_STOP) -> None:
        self._send(flow, FlowOpening(ASSET, Direction.LONG, value, 2, protection))

    def closes(self, flow: Flow) -> None:
        self._send(flow, FlowClosing(ASSET))

    def held(self) -> HeldPosition | None:
        """The one position the exchange keeps on the asset."""
        positions = [held for (_, coin), held in self.platform.order_exchange.positions.items() if coin == ASSET]
        return positions[0] if positions else None

    def _send(self, flow: Flow, order: FlowOrder) -> None:
        command = ExecuteFlowOrdersCommand(flow.assigned_account_id, flow.id.value, STARTED_AT, (order,))
        outcome = flow_orders(self.platform, flow.tenant_id).execute(command)
        assert [sent.execution is not None for sent in outcome.orders] == [True]

    def _followed(self, access: TradingAccess, order: MarketOrder | LimitOrder, execution: Execution) -> None:
        address = access.value("account_address")
        reader = self.platform.activity_reader
        fills = reader.executions.setdefault(address, [])
        signed = execution.filled_size if order.is_buy else -execution.filled_size
        fills.append(
            LedgerExecution(
                fill_id=str(order.id.value),
                exchange_order_id=str(order.id.value),
                order_id=order.id.value,
                asset=order.coin,
                size=signed,
                price=execution.average_price,
                fee=execution.fee,
                realized_pnl=execution.realized_pnl,
                start_position=sum((fill.size for fill in fills), Decimal(0)),
                liquidation=False,
                executed_at=execution.executed_at,
            )
        )
        positions = tuple(
            _shown(held) for (holder, _), held in self.platform.order_exchange.positions.items() if holder == address
        )
        reader.activities[address] = an_activity(positions=positions)


def _shown(held: HeldPosition) -> AccountPosition:
    side = TradeSide.LONG if held.direction is Direction.LONG else TradeSide.SHORT
    margin = held.size * held.entry_price / held.leverage
    return AccountPosition(
        held.coin, side, held.size, margin, Decimal(0), held.leverage, held.entry_price, held.entry_price
    )

from autotrading.application.orders.execute_flow_orders import ExecuteFlowOrdersCommand, ExecuteFlowOrdersUseCase
from autotrading.application.orders.follow_flow_orders import FollowFlowOrdersCommand, FollowFlowOrdersUseCase
from autotrading.application.orders.ports import UniverseExitsPort
from autotrading.domain.orders.flow_order import FlowClosing
from autotrading.domain.orders.order import Order


class CloseUniverseExitsUseCase:
    """Closes the positions of a flow on the assets that left its automatic universe, in the cycle that saw them leave
    (R7.2.4, ADR universo-automatico-degli-asset-per-volume).

    The closings are orders of the cycle, whole and at the market price whatever the execution of the flow: the asset is
    no longer the flow's, so nothing is left waiting on it. An asset without a position sends nothing; each closing
    executed enters the history with the reason of the universe.
    """

    def __init__(self, execute: ExecuteFlowOrdersUseCase, follow: FollowFlowOrdersUseCase) -> None:
        self._execute = execute
        self._follow = follow

    def execute(self, exits: UniverseExitsPort) -> tuple[Order, ...]:
        closings = tuple(FlowClosing(asset) for asset in exits.assets)
        sent = self._execute.execute(ExecuteFlowOrdersCommand(exits.account_id, exits.flow_id, exits.cycle, closings))
        self._follow.execute(
            FollowFlowOrdersCommand(
                exits.flow_id,
                exits.flow_name,
                exits.cycle,
                sent.orders,
                sent.unprotected,
                universe_exits=frozenset(exits.assets),
            )
        )
        return sent.orders

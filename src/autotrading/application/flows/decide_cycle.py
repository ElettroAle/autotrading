from uuid import UUID

from autotrading.application.flows.ports import (
    CycleContext,
    CycleDecisions,
    FlowAgentPort,
    StrategyContext,
    StrategyDecisions,
)
from autotrading.domain.flows.classic_strategy import StrategyCycle


class DecideCycleUseCase:
    """The decisions for the cycle: the model of the flow with the key of its tenant (R1.4.4), or the classic strategy
    of the flow on the data of its sources, without any model (R7.1.1, ADR
    tipo-di-strategia-e-forza-relativa-deterministica).
    """

    def __init__(self, agent: FlowAgentPort) -> None:
        self._agent = agent

    def execute(
        self,
        flow_id: UUID,  # noqa: ARG002 - the signature of the port
        context: CycleContext | StrategyContext,
    ) -> CycleDecisions | StrategyDecisions:
        if isinstance(context, StrategyContext):
            return StrategyDecisions(context.flow, context.strategy.decide(_strategy_cycle(context)))
        return CycleDecisions(context.flow, self._agent.execute(context.question))


def _strategy_cycle(context: StrategyContext) -> StrategyCycle:
    cycle_flow = context.flow
    positions = {position.asset: position.side for position in cycle_flow.positions}
    return StrategyCycle(cycle_flow.configuration.assets, context.data, positions)

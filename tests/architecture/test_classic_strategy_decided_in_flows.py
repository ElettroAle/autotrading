"""ADR-tipo-di-strategia-e-forza-relativa-deterministica (R7.1.1, R7.2.5): a classic strategy decides in the domain of
`flows`, the context that owns the cycle; the step that decides asks the strategy for a classic flow before, and
instead of, the agent; a flow saved without a kind is discretionary, so nothing that exists changes behaviour.
"""

import ast
import inspect
import textwrap

from autotrading.application.flows import decide_cycle
from autotrading.domain.flows.classic_strategy import ClassicStrategy
from autotrading.domain.flows.flow_configuration import FlowConfiguration
from autotrading.domain.flows.strategy_kind import StrategyKind
from tests.support.architecture import SourceModule, source_modules

STRATEGY_BASE = ClassicStrategy.__name__
STRATEGY_HOME = "domain/flows/"
STRATEGY_CONTEXT = "StrategyContext"


def misplaced_strategies(modules: list[SourceModule]) -> set[str]:
    """The modules outside the domain of the flows that define a classic strategy."""
    return {
        module.path
        for module in modules
        for node in ast.walk(module.tree)
        if isinstance(node, ast.ClassDef)
        and any(isinstance(base, ast.Name) and base.id == STRATEGY_BASE for base in node.bases)
        and not module.path.startswith(STRATEGY_HOME)
    }


def asks_the_agent_first(source: str) -> bool:
    """Whether the step that decides can reach the agent before it has given a classic flow to its strategy."""
    execute = next(
        node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.FunctionDef) and node.name == "execute"
    )
    for statement in execute.body:
        if isinstance(statement, ast.If) and STRATEGY_CONTEXT in ast.unparse(statement.test):
            return "_agent" in ast.unparse(statement)
        if "_agent" in ast.unparse(statement):
            return True
    return True


def test_adr_tipo_di_strategia_a_classic_strategy_is_defined_only_in_the_domain_of_the_flows() -> None:
    assert misplaced_strategies(source_modules()) == set()


def test_adr_tipo_di_strategia_a_strategy_defined_outside_the_flows_is_found() -> None:
    text = "class Momentum(ClassicStrategy):\n    key = 'momento'\n"
    violating = SourceModule.parse("domain/agent/momentum.py", text)
    conforming = SourceModule.parse("domain/flows/momentum.py", text)

    assert misplaced_strategies([violating, conforming]) == {"domain/agent/momentum.py"}


def test_adr_tipo_di_strategia_a_classic_flow_is_decided_without_the_agent() -> None:
    assert not asks_the_agent_first(textwrap.dedent(inspect.getsource(decide_cycle.DecideCycleUseCase)))


def test_adr_tipo_di_strategia_a_step_that_asks_the_agent_of_a_classic_flow_is_found() -> None:
    violating = """
def execute(self, flow_id, context):
    reply = self._agent.execute(context.question)
    if isinstance(context, StrategyContext):
        return StrategyDecisions(context.flow, context.strategy.decide(context))
    return CycleDecisions(context.flow, reply)
"""
    conforming = """
def execute(self, flow_id, context):
    if isinstance(context, StrategyContext):
        return StrategyDecisions(context.flow, context.strategy.decide(context))
    return CycleDecisions(context.flow, self._agent.execute(context.question))
"""

    assert asks_the_agent_first(violating)
    assert not asks_the_agent_first(conforming)


def test_adr_tipo_di_strategia_a_flow_saved_without_a_kind_is_discretionary() -> None:
    assert FlowConfiguration.__dataclass_fields__["strategy_kind"].default is StrategyKind.DISCRETIONARY
    assert StrategyKind.named(None) is StrategyKind.DISCRETIONARY

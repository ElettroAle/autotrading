"""ADR-periodo-chiuso-sul-valore-attuale-del-flusso (Bug 849): the gain in the period, the return of the statistics and
the return and drawdown of the ranking are measured on the curve of the period, which one rule of the domain builds,
`period_curve`: the equity the cycles recorded, closed on the value of the flow read now when the window reaches now.
Every module that measures one of them takes its curve from that rule, and no other module decides whether a window
reaches now.
"""

import ast

import pytest

from tests.support.architecture import SOURCE_ROOT, SourceModule, source_modules

CANONICAL = "domain/flows/period_curve.py"
CANONICAL_NAME = "period_curve"
CURVE_READER = "ReadPeriodCurveCommand"
MEASURES = frozenset({"FlowResults", "FlowStatistics", "FlowRanking"})
REACHES = "reaches"
WINDOW_MODULE = "domain/flows/statistics_period.py"

# The statistics measured on the equity the cycles recorded alone: the period stops at the last cycle (Bug 849).
ON_THE_CYCLES_ALONE = """
class ReadFlowStatisticsUseCase:
    def execute(self, command):
        values = self._equity.of_flow(flow.id.value, window.ending_by(now))
        return FlowStatistics.of(positions, cost, values, changes)
"""
# The rule of the window reaching now written again beside the canonical one.
RULE_REPEATED = """
class RankFlowsUseCase:
    def _rankings(self, window, now):
        snapshots = self._period_curve.execute(ReadPeriodCurveCommand(flow.id, window, now))
        if window.reaches(now):
            snapshots = [*snapshots, EquitySnapshot.of_state(now, state)]
        yield FlowRanking.of(flow.id.value, flow.name.value, snapshots, statistics, changes)
"""
THROUGH_THE_READER = """
class RankFlowsUseCase:
    def _rankings(self, window, now):
        snapshots = self._period_curve.execute(ReadPeriodCurveCommand(flow.id, window, now))
        yield FlowRanking.of(flow.id.value, flow.name.value, snapshots, statistics, changes)
"""
THROUGH_THE_RULE = """
class ReadFlowResultsUseCase:
    def execute(self, command):
        snapshots = period_curve(window, recorded, now, state_now)
        return FlowResults.of(state, snapshots, failed_cycles)
"""


def _names_called(module: SourceModule) -> set[str]:
    return {
        node.func.id for node in ast.walk(module.tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }


def _measures_a_period(module: SourceModule) -> bool:
    return any(
        isinstance(node, ast.Attribute)
        and node.attr == "of"
        and isinstance(node.value, ast.Name)
        and node.value.id in MEASURES
        for node in ast.walk(module.tree)
    )


def _decides_whether_a_window_reaches_now(module: SourceModule) -> list[int]:
    return [
        node.lineno
        for node in ast.walk(module.tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == REACHES
    ]


def period_curve_findings(module: SourceModule) -> list[str]:
    """Where the module measures a period without the curve of the rule, or repeats the rule, as path and reason."""
    location = f"src/autotrading/{module.path}"
    findings: list[str] = []
    if (
        module.path.startswith("application/")
        and _measures_a_period(module)
        and not _names_called(module) & {CANONICAL_NAME, CURVE_READER}
    ):
        findings.append(f"{location}: misura un periodo senza la curva di {CANONICAL_NAME} ({CANONICAL})")
    if module.path not in {CANONICAL, WINDOW_MODULE}:
        findings.extend(
            f"{location}:{line}: decide se la finestra arriva a ora fuori da {CANONICAL}"
            for line in _decides_whether_a_window_reaches_now(module)
        )
    return findings


def test_adr_periodo_chiuso_every_period_is_measured_on_the_curve_of_the_rule() -> None:
    found = [finding for module in source_modules(SOURCE_ROOT) for finding in period_curve_findings(module)]

    assert found == []


def test_adr_periodo_chiuso_the_rule_of_the_curve_exists_in_the_domain() -> None:
    [module] = [module for module in source_modules(SOURCE_ROOT) if module.path == CANONICAL]

    functions = {node.name for node in ast.walk(module.tree) if isinstance(node, ast.FunctionDef)}
    assert CANONICAL_NAME in functions
    assert _decides_whether_a_window_reaches_now(module) != []


@pytest.mark.parametrize("text", [ON_THE_CYCLES_ALONE, RULE_REPEATED])
def test_adr_periodo_chiuso_a_period_measured_apart_from_the_rule_is_found(text: str) -> None:
    module = SourceModule.parse("application/flows/rank_flows.py", text)

    assert len(period_curve_findings(module)) == 1


@pytest.mark.parametrize("text", [THROUGH_THE_READER, THROUGH_THE_RULE])
def test_adr_periodo_chiuso_a_period_measured_on_the_curve_of_the_rule_is_not_found(text: str) -> None:
    module = SourceModule.parse("application/flows/read_flow_results.py", text)

    assert period_curve_findings(module) == []

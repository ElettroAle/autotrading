"""ADR-punti-dell-equity-curve-calcolati-una-volta-per-lettura: a curve and its points are computed only where an
object is built, in its construction or by the use case that answers the request, so no reading of a point or of its
change computes them again.
"""

import ast

from tests.support.architecture import SOURCE_ROOT, SourceModule, source_modules

COMPUTATIONS = {"curve_of", "FlowEquity"}
# The construction of an object and the use case that builds the curve of a request, each run once.
ONCE = {"__post_init__", "execute"}

PER_READING = """
class FlowEquity:
    @property
    def points(self):
        return curve_of(self.snapshots, self.readings)
"""
PER_CONSTRUCTION = """
class FlowEquity:
    def __post_init__(self):
        object.__setattr__(self, "points", curve_of(self.snapshots, self.readings))
"""


def computations_outside_construction(tree: ast.AST) -> list[str]:
    """The functions that compute a curve or build one at each call, not once."""
    return sorted(
        function.name
        for function in ast.walk(tree)
        if isinstance(function, ast.FunctionDef) and function.name not in ONCE
        for node in ast.walk(function)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in COMPUTATIONS
    )


def offences(modules: list[SourceModule]) -> list[str]:
    return [f"{module.path}: {name}" for module in modules for name in computations_outside_construction(module.tree)]


def test_adr_punti_dell_equity_curve_no_reading_computes_the_curve_again() -> None:
    assert offences(source_modules(SOURCE_ROOT)) == []


def test_adr_punti_dell_equity_curve_the_rule_catches_a_computation_at_each_reading() -> None:
    assert computations_outside_construction(ast.parse(PER_READING)) == ["points"]
    assert computations_outside_construction(ast.parse(PER_CONSTRUCTION)) == []

"""ADR-letture-di-mercato-di-un-asset-in-parallelo: the indicators ask the market readings of an asset in one group,
through the port of the parallel reads of their context; the port has no wait of its own and the threads adapter behind
it is the one the bootstrap wires for the cycles and for the trial of a source.
"""

import ast
import inspect
from pathlib import Path

import pytest

from autotrading.adapters.outbound.threads.parallel_reads import ThreadPoolParallelReadsAdapter
from autotrading.application.sources import read_indicators, source_readers
from autotrading.application.sources.ports import ParallelReadsPort
from tests.support.architecture import SOURCE_ROOT

BOOTSTRAP = Path(SOURCE_ROOT) / "bootstrap.py"
MARKET_READINGS = ("candles", "snapshot")
GROUP = "read_all"
ADAPTER = ThreadPoolParallelReadsAdapter.__name__
CYCLE_FACTORY, WORKER_FACTORY = "cycle_of", "worker_use_cases"


def method_calls_of(tree: ast.AST) -> list[ast.Attribute]:
    """The methods called on an object under the node, one for every call."""
    calls = [node.func for node in ast.walk(tree) if isinstance(node, ast.Call)]
    return [call for call in calls if isinstance(call, ast.Attribute)]


def calls_of(source: str) -> list[str]:
    return [call.attr for call in method_calls_of(ast.parse(source))]


def readings_outside_a_group(source: str) -> list[str]:
    """The market readings a module runs itself, one after the other: a reading of a group is only the body of a
    lambda, run by who receives the group."""
    tree = ast.parse(source)
    deferred = [call for node in ast.walk(tree) if isinstance(node, ast.Lambda) for call in method_calls_of(node)]
    return [call.attr for call in method_calls_of(tree) if call.attr in MARKET_READINGS and call not in deferred]


def factories_that_wire(source: str, name: str) -> set[str]:
    """The top-level functions of the bootstrap that mention the name."""
    functions = [node for node in ast.parse(source).body if isinstance(node, ast.FunctionDef)]
    return {
        function.name
        for function in functions
        if name in {node.id for node in ast.walk(function) if isinstance(node, ast.Name)}
    }


def source_of(module: object) -> str:
    return Path(str(getattr(module, "__file__", ""))).read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("source", "outside"),
    [
        ("short = self._market.candles(asset, timeframe, count, now)\n", ["candles"]),
        ("snapshot = self._market.snapshot(asset)\n", ["snapshot"]),
        (
            "long = self._market.candles(asset)\n"
            "self._reads.read_all({'short': lambda: self._market.candles(asset)})\n",
            ["candles"],
        ),
        ("self._reads.read_all({'short': lambda: self._market.candles(asset)})\n", []),
    ],
)
def test_adr_letture_di_mercato_di_un_asset_in_parallelo_a_reading_outside_the_group_is_found(
    source: str, outside: list[str]
) -> None:
    assert readings_outside_a_group(source) == outside


def test_adr_letture_di_mercato_di_un_asset_in_parallelo_the_indicators_read_the_market_in_one_group_only() -> None:
    source = source_of(read_indicators)

    assert readings_outside_a_group(source) == []
    assert calls_of(source).count(GROUP) == 1


def test_adr_letture_di_mercato_di_un_asset_in_parallelo_the_port_has_one_method_and_no_wait_of_its_own() -> None:
    methods = [name for name in vars(ParallelReadsPort) if not name.startswith("_")]

    assert methods == [GROUP]
    assert list(inspect.signature(ParallelReadsPort.read_all).parameters) == ["self", "reads"]


def test_adr_letture_di_mercato_di_un_asset_in_parallelo_the_readers_hand_the_port_to_the_indicators() -> None:
    readers_of = inspect.signature(source_readers.readers_of)

    assert readers_of.parameters["reads"].annotation is ParallelReadsPort


def test_adr_letture_di_mercato_di_un_asset_in_parallelo_the_bootstrap_wires_the_threads_for_cycles_and_trials() -> (
    None
):
    assert factories_that_wire(BOOTSTRAP.read_text(encoding="utf-8"), ADAPTER) == {CYCLE_FACTORY, WORKER_FACTORY}

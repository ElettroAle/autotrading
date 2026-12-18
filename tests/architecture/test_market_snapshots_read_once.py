"""ADR-valori-correnti-del-mercato-letti-una-volta-per-raccolta: the current values of the market are remembered by a
decorator of MarketDataPort in `process_memory/`, whose store the composition creates once; the worker mounts it for
the cycles and for the trial of a source, the API never does, and a reading stays valid half a minute.
"""

import ast

import pytest

from autotrading.adapters.outbound.process_memory.configuration import _ProcessMemorySettings
from autotrading.adapters.outbound.process_memory.market_data import ProcessMemoryMarketDataAdapter
from autotrading.application.sources.ports import MarketDataPort
from tests.support.architecture import SOURCE_ROOT, Rule, SourceModule, violations_of

FOLDER = "adapters/outbound/process_memory"
MODULE = f"{FOLDER}/market_data.py"
COMPOSITION = "process_memory_market_data_adapters"
STORE = "_MarketSnapshotsStore"
API_FACTORIES = ("create_application", "create_mcp_application")
WORKER_FACTORY = "create_worker_application"
# The factories of the worker that hand the sources to the cycles and to the trial of a source.
CYCLES, TRIALS = "cycle_of", "worker_use_cases"
DECORATOR_RECEIVING_ANOTHER_PORT = """
from autotrading.application.sources.ports import MarketDataPort, PriceHistoryPort

class ProcessMemoryMarketDataAdapter(MarketDataPort):
    def __init__(self, decorated: MarketDataPort, prices: PriceHistoryPort) -> None: ...
"""
STORE_IN_A_MODULE_VARIABLE = f"_STORE = {STORE}(30.0)\n"
STORE_OF_THE_COMPOSITION = f"def {COMPOSITION}(market):\n    store = {STORE}(30.0)\n"


def _functions(source: str) -> dict[str, ast.FunctionDef]:
    return {node.name: node for node in ast.parse(source).body if isinstance(node, ast.FunctionDef)}


def _names(node: ast.AST) -> set[str]:
    return {name.id for name in ast.walk(node) if isinstance(name, ast.Name)}


def reached_from(source: str, factory: str) -> set[str]:
    """Every name the factory uses, also through the functions of the same module it calls."""
    functions = _functions(source)
    reached: set[str] = set()
    pending = [factory]
    while pending:
        name = pending.pop()
        if name in reached:
            continue
        reached.add(name)
        if name in functions:
            pending.extend(_names(functions[name]) - reached)
    return reached


def stores_outside_the_composition(source: str) -> list[str]:
    """The stores created outside any function: state the composition does not own."""
    assignments = [node for node in ast.parse(source).body if isinstance(node, ast.Assign | ast.AnnAssign)]
    return [ast.unparse(node) for node in assignments if STORE in ast.unparse(node)]


def orchestration_of(path: str, source: str) -> list[Rule]:
    return [
        violation.rule
        for violation in violations_of(SourceModule.parse(path, source))
        if violation.rule is Rule.ADAPTERS_DO_NOT_ORCHESTRATE
    ]


def bootstrap() -> str:
    return (SOURCE_ROOT / "bootstrap.py").read_text(encoding="utf-8")


def test_adr_valori_correnti_del_mercato_the_worker_mounts_the_memory_of_the_current_values() -> None:
    assert COMPOSITION in reached_from(bootstrap(), WORKER_FACTORY)


@pytest.mark.parametrize("factory", API_FACTORIES)
def test_adr_valori_correnti_del_mercato_the_api_never_mounts_it(factory: str) -> None:
    assert COMPOSITION not in reached_from(bootstrap(), factory)


def test_adr_valori_correnti_del_mercato_cycles_and_trials_receive_the_sources_the_worker_composed_once() -> None:
    functions = _functions(bootstrap())

    assert not {COMPOSITION, "source_systems", "worker_source_systems"} & (
        _names(functions[CYCLES]) | _names(functions[TRIALS])
    )
    assert ast.unparse(functions[WORKER_FACTORY]).count("worker_source_systems(") == 1


def test_adr_valori_correnti_del_mercato_the_memory_is_a_decorator_of_the_same_port() -> None:
    source = (SOURCE_ROOT / MODULE).read_text(encoding="utf-8")

    assert MarketDataPort in ProcessMemoryMarketDataAdapter.__bases__
    assert orchestration_of(MODULE, source) == []
    assert orchestration_of(MODULE, DECORATOR_RECEIVING_ANOTHER_PORT) == [Rule.ADAPTERS_DO_NOT_ORCHESTRATE]


def test_adr_valori_correnti_del_mercato_the_store_is_created_by_the_composition_only() -> None:
    sources = [path.read_text(encoding="utf-8") for path in (SOURCE_ROOT / FOLDER).glob("*.py")]
    composition = (SOURCE_ROOT / FOLDER / "composition.py").read_text(encoding="utf-8")

    assert [store for source in sources for store in stores_outside_the_composition(source)] == []
    assert STORE in ast.unparse(_functions(composition)[COMPOSITION])
    assert stores_outside_the_composition(STORE_IN_A_MODULE_VARIABLE) == [f"_STORE = {STORE}(30.0)"]
    assert stores_outside_the_composition(STORE_OF_THE_COMPOSITION) == []


def test_adr_valori_correnti_del_mercato_the_port_reads_every_asset_in_one_reading() -> None:
    assert {"snapshots", "snapshot"} <= set(vars(MarketDataPort))


def test_adr_valori_correnti_del_mercato_a_reading_stays_valid_thirty_seconds() -> None:
    assert _ProcessMemorySettings().market_snapshots_validity_seconds == 30.0

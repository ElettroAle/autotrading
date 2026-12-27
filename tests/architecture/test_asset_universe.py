"""ADR-universo-automatico-degli-asset-per-volume: the universe is chosen again inside the cycle, as its first job
before the account and the sources; the rule of the choice lives in the domain of the flows; the market data come
through a port of the flows realized only by the Hyperliquid adapter; the updates are kept in a table of their own under
the row level security of the tenant; a configuration without the universe is the list of today.
"""

import ast
import inspect
import textwrap
from pathlib import Path

from autotrading.application.flows.ports import UniverseMarketsPort
from autotrading.application.flows.start_cycle_flow import StartCycleFlowUseCase
from autotrading.domain.flows.flow_configuration import FlowConfiguration

REPOSITORY = Path(__file__).resolve().parents[2]
SOURCE = REPOSITORY / "src" / "autotrading"
MIGRATION = REPOSITORY / "migrations" / "versions" / "0071_flow_universes.py"
RULE_MODULE = "domain/flows/asset_universe.py"
REALIZATION = "adapters/outbound/hyperliquid/markets.py"
PORT_METHOD = "histories"
FIRST_JOBS = ["_waiting", "_refresh_universe", "_reconcile", "_read_flow", "_read_round_trip_cost"]
RULE_NAMES = {"chosen", "following", "universe_due", "next_universe_update"}


def _called_attributes(source: str) -> list[str]:
    """The attributes of `self` whose `execute` the code calls, in the order they are written."""
    called: list[tuple[int, int, str]] = []
    for node in ast.walk(ast.parse(source)):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "execute"):
            continue
        target = node.func.value
        if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) and target.value.id == "self":
            called.append((node.lineno, node.col_offset, target.attr))
    return [attribute for *_, attribute in sorted(called)]


def _defining(name: str, root: Path) -> list[str]:
    """The modules under the root that define a function or a method with the name."""
    return sorted(
        str(path.relative_to(SOURCE))
        for path in root.rglob("*.py")
        if any(
            isinstance(node, ast.FunctionDef) and node.name == name
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        )
    )


def test_adr_universo_automatico_the_universe_is_the_first_job_of_the_cycle_after_the_waiting_orders() -> None:
    source = textwrap.dedent(inspect.getsource(StartCycleFlowUseCase.execute))

    assert _called_attributes(source) == FIRST_JOBS


def test_adr_universo_automatico_a_universe_chosen_after_the_account_is_found() -> None:
    late = "def execute(self):\n    self._reconcile.execute(1)\n    self._refresh_universe.execute(2)\n"

    assert _called_attributes(late) != FIRST_JOBS


def test_adr_universo_automatico_the_rule_of_the_choice_lives_in_the_domain_of_the_flows() -> None:
    for name in sorted(RULE_NAMES):
        assert _defining(name, SOURCE) == [RULE_MODULE], name


def test_adr_universo_automatico_the_market_data_come_only_from_the_hyperliquid_adapter() -> None:
    assert PORT_METHOD in vars(UniverseMarketsPort)
    assert _defining(PORT_METHOD, SOURCE / "adapters") == [REALIZATION]


def test_adr_universo_automatico_the_updates_are_kept_under_the_row_level_security_of_the_tenant() -> None:
    migration = MIGRATION.read_text(encoding="utf-8")

    assert "ENABLE ROW LEVEL SECURITY" in migration
    assert "FORCE ROW LEVEL SECURITY" in migration
    assert "CREATE POLICY flow_universes_of_tenant ON flow_universes" in migration
    assert "current_setting('app.tenant_id', true)" in migration


def test_adr_universo_automatico_a_configuration_without_the_universe_is_the_list() -> None:
    field = FlowConfiguration.__dataclass_fields__["asset_universe"]

    assert field.default is None

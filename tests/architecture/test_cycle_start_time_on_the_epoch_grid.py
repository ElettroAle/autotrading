"""ADR-orario-fisso-dei-cicli-sulla-griglia-dall-epoca: the start time of the cycles is computed by the schedule alone,
on a grid from the epoch, with the anchor unchanged; every schedule of a flow is built with the start time of its
configuration, so no planning point forgets it; the start time lives in the document of the configuration version, with
no column of its own; the API, the MCP tools and the strategy file carry it; the dashboard has its field with the info
text and the refusal beside it, and the overview shows the next cycle with its UTC.
"""

import ast
from pathlib import Path

from tests.support.architecture import SOURCE_ROOT, SourceModule, source_modules

SCHEDULE_MODULE = "domain/flows/cycle_schedule.py"
SCHEDULE = "CycleSchedule"
PLANNED = "planned"
# anchor, interval and start time: a schedule built with fewer forgets the start time of the flow.
SCHEDULE_ARGUMENTS = 3
PLANNED_ARGUMENTS = 4
START_TIME = "cycle_start_time"
REPOSITORY = Path(__file__).resolve().parents[2]
TABLES = SOURCE_ROOT / "adapters" / "outbound" / "sqlalchemy" / "tables.py"
MIGRATIONS = REPOSITORY / "migrations" / "versions"
CARRIERS = (
    SOURCE_ROOT / "adapters" / "inbound" / "api" / "flows.py",
    SOURCE_ROOT / "adapters" / "inbound" / "api" / "strategy_document.py",
    SOURCE_ROOT / "adapters" / "inbound" / "mcp" / "flow_requests.py",
    SOURCE_ROOT / "adapters" / "inbound" / "mcp" / "flow_views.py",
    SOURCE_ROOT / "adapters" / "outbound" / "sqlalchemy" / "flow_repository.py",
)
DASHBOARD = REPOSITORY / "dashboard" / "src"
FLOW_FORM = DASHBOARD / "features" / "flow-editor" / "components" / "flow-form.tsx"
FORM_VALUES = DASHBOARD / "features" / "flow-editor" / "utils" / "flow-form.ts"
SUMMARY = DASHBOARD / "features" / "flows" / "components" / "results-summary.tsx"

# A schedule built beside the flow from its interval alone: its cycles would ignore the start time.
WITHOUT_START_TIME = """
schedule = CycleSchedule(row["cycle_anchor"], timedelta(minutes=row["configuration"]["cycle_minutes"]))
planned = CycleSchedule.planned(True, anchor, interval)
"""
WITH_START_TIME = """
schedule = CycleSchedule(anchor, interval, start_time)
planned = CycleSchedule.planned(True, anchor, interval, start_time)
"""
# The grid worked out outside the schedule: a second copy of the rule.
GRID_ELSEWHERE = """
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
first = EPOCH + start.offset + -((EPOCH - anchor) // interval) * interval
"""


def schedules_without_start_time(module: SourceModule) -> list[str]:
    """Every schedule of the module built without the start time, as path and line."""
    if module.path == SCHEDULE_MODULE:
        return []
    found = []
    for node in ast.walk(module.tree):
        if not isinstance(node, ast.Call):
            continue
        arguments = len(node.args) + len(node.keywords)
        if isinstance(node.func, ast.Name) and node.func.id == SCHEDULE and arguments < SCHEDULE_ARGUMENTS:
            found.append(f"src/autotrading/{module.path}:{node.lineno}")
        if _is_planned(node.func) and arguments < PLANNED_ARGUMENTS:
            found.append(f"src/autotrading/{module.path}:{node.lineno}")
    return found


def _is_planned(function: ast.expr) -> bool:
    return (
        isinstance(function, ast.Attribute)
        and function.attr == PLANNED
        and isinstance(function.value, ast.Name)
        and function.value.id == SCHEDULE
    )


def grids_outside_the_schedule(module: SourceModule) -> list[str]:
    """A grid of the start time worked out outside the schedule: its offset added to an origin of its own."""
    if module.path == SCHEDULE_MODULE:
        return []
    return [
        f"src/autotrading/{module.path}:{node.lineno}"
        for node in ast.walk(module.tree)
        if isinstance(node, ast.Attribute) and node.attr == "offset" and "start" in ast.unparse(node.value)
    ]


def start_time_columns(tables: str, migrations: list[str]) -> list[str]:
    """A column of the start time: it belongs to the document of the version."""
    return [f"column {START_TIME}" for text in (tables, *migrations) if START_TIME in text]


def dashboard_violations(form: str, values: str, summary: str) -> list[str]:
    found = []
    if "FLOW_FIELD_INFO.cycleStartTime" not in form or "errors.cycle_start_time" not in form:
        found.append("the start time has no field with its info text and its refusal beside it")
    if "'cycle_start_time'" not in values:
        found.append("taking the start time away does not reach the API")
    if "formatInstantWithUtc(" not in summary:
        found.append("the overview does not show the next cycle with its UTC")
    return found


def test_adr_orario_fisso_every_schedule_is_built_with_the_start_time() -> None:
    found = [location for module in source_modules(SOURCE_ROOT) for location in schedules_without_start_time(module)]

    assert found == [], f"ogni pianificazione riceve l'orario di partenza della configurazione: {found}"


def test_adr_orario_fisso_a_schedule_without_the_start_time_is_found() -> None:
    assert len(schedules_without_start_time(SourceModule.parse("adapters/x.py", WITHOUT_START_TIME))) == 2
    assert schedules_without_start_time(SourceModule.parse("adapters/x.py", WITH_START_TIME)) == []


def test_adr_orario_fisso_the_grid_is_computed_by_the_schedule_alone() -> None:
    found = [location for module in source_modules(SOURCE_ROOT) for location in grids_outside_the_schedule(module)]

    assert found == [], f"la griglia dell'orario si calcola solo in {SCHEDULE_MODULE}: {found}"


def test_adr_orario_fisso_a_grid_outside_the_schedule_is_found() -> None:
    assert grids_outside_the_schedule(SourceModule.parse("application/flows/x.py", GRID_ELSEWHERE))
    assert grids_outside_the_schedule(SourceModule.parse(SCHEDULE_MODULE, GRID_ELSEWHERE)) == []


def test_adr_orario_fisso_the_start_time_has_no_column_of_its_own() -> None:
    migrations = [path.read_text(encoding="utf-8") for path in sorted(MIGRATIONS.glob("*.py"))]

    assert start_time_columns(TABLES.read_text(encoding="utf-8"), migrations) == []


def test_adr_orario_fisso_a_column_of_the_start_time_is_found() -> None:
    assert start_time_columns('Column("cycle_start_time", String(5))', []) == ["column cycle_start_time"]


def test_adr_orario_fisso_the_api_the_mcp_tools_the_strategy_file_and_the_versions_carry_the_start_time() -> None:
    missing = [path.name for path in CARRIERS if START_TIME not in path.read_text(encoding="utf-8")]

    assert missing == []


def test_adr_orario_fisso_the_dashboard_has_the_field_and_the_utc_of_the_next_cycle() -> None:
    found = dashboard_violations(
        FLOW_FORM.read_text(encoding="utf-8"),
        FORM_VALUES.read_text(encoding="utf-8"),
        SUMMARY.read_text(encoding="utf-8"),
    )

    assert found == []


def test_adr_orario_fisso_a_dashboard_without_the_field_or_the_utc_is_found() -> None:
    assert dashboard_violations("<input {...register('cycle_minutes')} />", "", "{formatInstant(nextCycleAt)}") == [
        "the start time has no field with its info text and its refusal beside it",
        "taking the start time away does not reach the API",
        "the overview does not show the next cycle with its UTC",
    ]

"""The tools of the trials call the use cases of the API for the tenant of the token (R4.2.1, ADR
coda-delle-prove-nel-worker)."""

from decimal import Decimal

from autotrading.adapters.inbound.mcp.reading_tools import PERIOD_NAMES
from autotrading.domain.agent.model_catalog import ModelCatalog
from autotrading.domain.agent.model_definition import ModelDefinition
from tests.support.flows import OPENROUTER_MODEL, scenario_catalog
from tests.support.json_values import json_objects
from tests.support.mcp_session import McpSession, body_of
from tests.support.trials import FIRST_OCTOBER, THIRD_OCTOBER, Trials

READINGS = {"estimate_flow_trial", "list_trials", "read_trial", "list_trial_cycles"}
ENDINGS = {"cancel_trial", "delete_trial"}


def a_platform() -> tuple[Trials, McpSession, dict[str, str]]:
    trials = Trials()
    trials.history.drift.update(BTC=Decimal(100), ETH=Decimal("-0.5"))
    flow = trials.add_flow()
    period = {"flow_id": str(flow.id.value), "since": FIRST_OCTOBER.isoformat(), "until": THIRD_OCTOBER.isoformat()}
    return trials, McpSession(trials.platform), period


def test_only_the_readings_are_read_only_and_only_the_endings_destroy() -> None:
    _, mcp, _ = a_platform()
    tools = {tool.name: tool.annotations for tool in mcp.tools_as("anna") if "trial" in tool.name}
    assert set(tools) == READINGS | ENDINGS | {"start_flow_trial"}
    for name, annotations in tools.items():
        assert annotations is not None
        assert (annotations.read_only_hint, bool(annotations.destructive_hint)) == (name in READINGS, name in ENDINGS)


def test_a_trial_is_estimated_started_read_and_deleted() -> None:
    trials, mcp, period = a_platform()
    estimate = mcp.call_as("anna", "estimate_flow_trial", period | {"parameters": {"deboli": "0"}}).structured_content
    assert estimate is not None
    assert (estimate["cycles"], estimate["model_cost_usd"]) == (48, "0")
    assert mcp.call_as("anna", "start_flow_trial", period).is_error
    changes = {"confirmed": True, "assets": ["BTC", "ETH"], "capital": "900"}
    started = mcp.call_as("anna", "start_flow_trial", period | changes).structured_content
    assert started is not None
    assert (started["status"], started["capital"], started["assets"]) == ("in coda", "900", ["BTC", "ETH"])
    trial = {"trial_id": started["id"]}

    trials.run_queue()

    listed = mcp.call_as("anna", "list_trials", {}).structured_content
    assert listed is not None
    [summary] = json_objects(listed["trials"])
    assert (summary["status"], summary["cycles_done"]) == ("conclusa", 48)
    detail = mcp.call_as("anna", "read_trial", trial).structured_content
    assert detail is not None
    assert len(json_objects(detail["equity"])) == 49
    cycles = mcp.call_as("anna", "list_trial_cycles", trial).structured_content
    assert cycles is not None
    assert len(json_objects(cycles["cycles"])) == 48
    assert mcp.call_as("anna", "cancel_trial", trial).is_error
    assert mcp.call_as("anna", "delete_trial", trial).structured_content == {"deleted": started["id"]}
    assert body_of(mcp.call_as("anna", "read_trial", trial))["status"] == 404


def test_another_user_finds_nothing_and_a_queued_trial_is_cancelled() -> None:
    _, mcp, period = a_platform()
    started = mcp.call_as("anna", "start_flow_trial", period | {"confirmed": True}).structured_content
    assert started is not None
    trial = {"trial_id": started["id"]}
    assert body_of(mcp.call_as("bruno", "read_trial", trial))["status"] == 404
    cancelled = mcp.call_as("anna", "cancel_trial", trial).structured_content
    assert cancelled is not None
    assert cancelled["status"] == "annullata"


def test_the_periods_of_a_trial_are_those_of_every_reading() -> None:
    _, mcp, _ = a_platform()
    described = {tool.name: tool.description or "" for tool in mcp.tools_as("anna")}

    assert PERIOD_NAMES in described["read_trial"]
    assert PERIOD_NAMES in described["read_flow_equity"]


class _AliasedCatalog(ModelCatalog):
    def find(self, name: str) -> ModelDefinition:
        return super().find(name.removesuffix(":latest"))


def test_the_cutoff_tool_answers_with_the_model_as_it_was_kept() -> None:
    trials = Trials()
    trials.platform.model_catalog = _AliasedCatalog(scenario_catalog().models)
    mcp = McpSession(trials.platform)
    asked = {"model": f"{OPENROUTER_MODEL}:latest", "cutoff": "2026-07-01"}

    answer = mcp.call_as("anna", "set_model_cutoff", asked).structured_content

    assert answer == {"model": OPENROUTER_MODEL, "cutoff": "2026-07-01"}

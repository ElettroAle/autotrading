"""The steps of the results of the trials (R4.2.4): the ranking with the trials and the accounts without them, from the
use cases of the tenant and from the tools of the MCP server.
"""

from dataclasses import dataclass, field
from decimal import Decimal
from uuid import UUID

import pytest
from pytest_bdd import given, then, when

from autotrading.application.flows.rank_flows import RankFlowsCommand
from autotrading.application.flows.read_account_total import ReadAccountTotalCommand
from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.flow_ranking import FlowRanking
from tests.fakes.equity_snapshots import InMemoryEquitySnapshotRepositoryAdapter
from tests.support.json_values import json_objects
from tests.support.mcp_session import McpSession, body_of
from tests.support.trials import Trials

ZERO = Decimal(0)
CAPITAL = Decimal(1000)


@dataclass
class ResultsScenario:
    trials: Trials = field(default_factory=Trials)
    trial_id: str = ""
    rows: tuple[FlowRanking, ...] = ()
    unasked: tuple[FlowRanking, ...] = ()
    tool_rows: list[dict[str, object]] = field(default_factory=list)
    tool_unasked: list[dict[str, object]] = field(default_factory=list)
    account_figures: tuple[object, ...] = ()
    refusals: list[int] = field(default_factory=list)


@pytest.fixture
def results() -> ResultsScenario:
    return ResultsScenario()


@given('che "anna" ha la prova "alfa ottobre" conclusa e il flusso live "alfa"')
def a_trial_beside_the_flow(results: ResultsScenario) -> None:
    results.trials.history.drift.update(BTC=Decimal(5), ETH=Decimal("-0.5"))
    flow = results.trials.add_flow()
    equity = InMemoryEquitySnapshotRepositoryAdapter(results.trials.platform.equity_snapshots, flow.tenant_id)
    equity.record(EquitySnapshot(flow.id.value, results.trials.now, CAPITAL, ZERO, ZERO, ZERO, ZERO))
    results.trial_id = str(results.trials.tried().trial.id.value)


def _ranked(results: ResultsScenario, command: RankFlowsCommand) -> tuple[FlowRanking, ...]:
    return results.trials.platform.use_cases_of("anna").rank_flows.execute(command)


@when('"anna" apre la classifica includendo le prove')
def rank_with_trials(results: ResultsScenario, request: pytest.FixtureRequest) -> None:
    if "mcp" not in request.node.nodeid.rsplit("/", 1)[-1]:
        results.rows = _ranked(results, RankFlowsCommand(include_trials=True))
        results.unasked = _ranked(results, RankFlowsCommand())
        return
    session = McpSession(results.trials.platform)
    asked = body_of(session.call_as("anna", "rank_flows", {"include_trials": True}))
    results.tool_rows = json_objects(asked["flows"])
    results.tool_unasked = json_objects(body_of(session.call_as("anna", "rank_flows", {}))["flows"])


@then('la prova compare marcata accanto ad "alfa"')
def trial_marked(results: ResultsScenario) -> None:
    if results.tool_rows:
        marked = {(row["flow_name"], row["kind"], row["trial_id"]) for row in results.tool_rows}
    else:
        marked = {
            (row.flow_name, "flow" if row.trial is None else "trial", None if row.trial is None else str(row.trial.id))
            for row in results.rows
        }
    assert marked == {("alfa", "flow", None), ("alfa", "trial", results.trial_id)}


@then("senza chiederle non compare")
def trial_not_asked(results: ResultsScenario) -> None:
    if results.tool_unasked:
        assert [row["kind"] for row in results.tool_unasked] == ["flow"]
        return
    assert [row.trial for row in results.unasked] == [None]


def _account_figures(results: ResultsScenario) -> tuple[object, ...]:
    use_cases = results.trials.platform.use_cases_of("anna")
    flow = results.trials.flow("anna", "alfa")
    assert flow.account_id is not None
    total = use_cases.read_account_total.execute(ReadAccountTotalCommand(flow.account_id))
    return (use_cases.list_accounts.execute(), total)


@when('"anna" apre il riepilogo dei conti')
def open_the_accounts(results: ResultsScenario) -> None:
    results.account_figures = _account_figures(results)


@then("i risultati della prova non sono sommati a nessun conto")
def nothing_added(results: ResultsScenario) -> None:
    results.trials.platform.use_cases_of("anna").delete_trial.execute(UUID(results.trial_id))
    assert _account_figures(results) == results.account_figures


@when("un client senza accesso chiede la classifica con le prove")
def without_access(results: ResultsScenario) -> None:
    call = {"name": "rank_flows", "arguments": {"include_trials": True}}
    request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": call}
    results.refusals.append(McpSession(results.trials.platform).post("/mcp", request).status_code)


@then("la richiesta è rifiutata")
def refused(results: ResultsScenario) -> None:
    assert results.refusals == [401]

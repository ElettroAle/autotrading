from decimal import Decimal

from tests.support.api_session import ApiSession
from tests.support.json_values import json_objects
from tests.support.mcp_session import McpSession, body_of
from tests.support.trials import Trials


def a_completed_trial() -> tuple[Trials, str]:
    trials = Trials()
    trials.history.drift.update(BTC=Decimal(5), ETH=Decimal("-0.5"))
    trials.add_flow()
    return trials, str(trials.tried().trial.id.value)


def test_the_api_marks_the_trial_rows_of_the_ranking_only_when_asked() -> None:
    trials, trial_id = a_completed_trial()
    api = ApiSession(trials.platform)
    [row] = json_objects(api.get_as("anna", "/flows/ranking?include_trials=true").json())
    assert (row["kind"], row["trial_id"], row["flow_name"]) == ("trial", trial_id, "alfa")
    assert row["trial_since"] is not None
    assert api.get_as("anna", "/flows/ranking").json() == []


def test_the_api_lists_the_figures_and_reads_the_curve_in_percent() -> None:
    trials, trial_id = a_completed_trial()
    api = ApiSession(trials.platform)
    [listed] = json_objects(api.get_as("anna", "/trials").json())
    assert Decimal(str(listed["return_percent"])) > 0
    assert listed["max_drawdown_percent"] is not None
    equity = json_objects(api.get_as("anna", f"/trials/{trial_id}").json()["equity"])
    assert equity[0]["change_percent"] == "0.00"
    assert api.get_as("anna", f"/trials/{trial_id}?period=24h").json()["equity"] == []


def test_the_tools_give_the_same_figures_and_curve() -> None:
    trials, trial_id = a_completed_trial()
    session = McpSession(trials.platform)
    [listed] = json_objects(body_of(session.call_as("anna", "list_trials", {}))["trials"])
    assert Decimal(str(listed["return_percent"])) > 0
    read = body_of(session.call_as("anna", "read_trial", {"trial_id": trial_id}))
    assert Decimal(str(json_objects(read["equity"])[0]["change_percent"])) == 0
    narrow = body_of(session.call_as("anna", "read_trial", {"trial_id": trial_id, "period": "24h"}))
    assert narrow["equity"] == []

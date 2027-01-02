from dataclasses import replace
from decimal import Decimal

from autotrading.application.agent.register_provider_key import RegisterProviderKeyCommand
from autotrading.domain.flows.model_cutoff import UNKNOWN_CUTOFF
from tests.support.api_session import ApiSession
from tests.support.flow_steps import valid_command
from tests.support.flows import ANTHROPIC_MODEL, OPENROUTER_MODEL, scenario_catalog
from tests.support.json_values import json_at, json_objects
from tests.support.provider_key import key_values
from tests.support.trials import FIRST_OCTOBER, PARAMETERS, THIRD_OCTOBER, Trials

PERIOD = {"since": FIRST_OCTOBER.isoformat(), "until": THIRD_OCTOBER.isoformat()}


def a_platform() -> tuple[Trials, ApiSession, str]:
    trials = Trials()
    trials.history.drift.update(BTC=Decimal(5), ETH=Decimal("-0.5"))
    flow = trials.add_flow()
    return trials, ApiSession(trials.platform), str(flow.id.value)


def a_discretionary_flow(trials: Trials, *providers: str) -> str:
    """A flow of anna that decides with a model every hour, with the keys of these providers registered."""
    trials.platform.model_catalog = scenario_catalog()
    use_cases = trials.platform.use_cases_of("anna")
    for provider in providers:
        use_cases.register_provider_key.execute(RegisterProviderKeyCommand(provider, key_values("K-TEST")))
    command = replace(
        valid_command(trials.platform, "anna", "discrezionale"), cycle_minutes=60, allocated_capital=Decimal(10)
    )
    return str(trials.platform.use_cases_of("anna").create_flow.execute(command).id.value)


def test_the_estimate_counts_the_cycles_and_starts_nothing() -> None:
    _, api, flow_id = a_platform()
    body = {
        **PERIOD,
        "capital": "900",
        "slippage_percent": "0.2",
        "parameters": {"forti": "1"},
        "assets": ["BTC", "ETH"],
    }
    response = api.post_as("anna", f"/flows/{flow_id}/trials/estimate", body)
    assert response.json() == {
        "cycles": 48,
        "model": None,
        "model_calls": 0,
        "model_cost_usd": "0",
        "cost_basis": None,
        "model_cutoff": None,
        "cutoff_origin": None,
        "potentially_tainted": False,
        "cutoff_warning": None,
        "capital": "900",
        "slippage_percent": "0.2",
    }
    assert api.get_as("anna", "/trials").json() == []


def test_a_trial_without_confirmation_or_with_an_unknown_field_is_refused() -> None:
    _, api, flow_id = a_platform()
    assert api.post_as("anna", f"/flows/{flow_id}/trials", PERIOD).status_code == 400
    assert api.post_as("anna", f"/flows/{flow_id}/trials", {**PERIOD, "capitale": "9"}).status_code == 422


def test_a_trial_is_started_listed_read_with_its_cycles_and_deleted() -> None:
    trials, api, flow_id = a_platform()
    started = api.post_as("anna", f"/flows/{flow_id}/trials", {**PERIOD, "confirmed": True})
    assert (started.status_code, started.json()["status"]) == (201, "in coda")
    trial = f"/trials/{started.json()['id']}"
    queued = api.get_as("anna", trial).json()
    assert (queued["statistics"], queued["equity"], queued["positions"]) == (None, [], [])
    trials.run_queue()
    [listed] = json_objects(api.get_as("anna", "/trials").json())
    assert (listed["status"], listed["cycles_done"], listed["flow_name"], listed["version"]) == (
        "conclusa",
        48,
        "alfa",
        1,
    )
    detail = api.get_as("anna", trial).json()
    assert len(detail["equity"]) == 49
    assert Decimal(detail["statistics"]["return_percent"]) > 0
    assert Decimal(detail["statistics"]["btc_return_percent"]) > 0
    cycles = json_objects(api.get_as("anna", f"{trial}/cycles").json())
    assert (len(cycles), cycles[0]["outcome"], json_at(cycles[0], "failure")) == (48, "concluso", None)
    assert [each["action"] for each in json_objects(cycles[0]["decisions"])] == ["apri", "apri"]
    assert api.get_as("anna", f"{trial}/cycles?page=2").json() == []
    assert api.post_as("anna", f"{trial}/cancel").status_code == 409
    assert api.delete_as("anna", trial).status_code == 204
    assert api.get_as("anna", trial).status_code == 404


def test_the_closed_positions_of_a_trial_carry_their_reason_and_results() -> None:
    trials, api, _ = a_platform()
    flow = trials.add_flow(name="stretto", parameters={**PARAMETERS, "deboli": "0", "take_profit": "1"})
    trials.history.drift.update(BTC=Decimal(100))
    started = api.post_as("anna", f"/flows/{flow.id.value}/trials", {**PERIOD, "confirmed": True}).json()
    trials.run_queue()
    detail = api.get_as("anna", f"/trials/{started['id']}").json()
    position = json_objects(detail["positions"])[0]
    assert (position["asset"], position["side"], position["reason"]) == ("BTC", "long", "take profit")
    assert Decimal(str(position["net_pnl"])) > 0
    assert detail["statistics"]["won"] >= 1


def test_a_queued_trial_is_cancelled_and_another_user_finds_nothing() -> None:
    _, api, flow_id = a_platform()
    started = api.post_as("anna", f"/flows/{flow_id}/trials", {**PERIOD, "confirmed": True}).json()
    assert api.get_as("bruno", f"/trials/{started['id']}").status_code == 404
    cancelled = api.post_as("anna", f"/trials/{started['id']}/cancel").json()
    assert (cancelled["status"], cancelled["finished_at"] is not None) == ("annullata", True)


def test_the_cutoff_of_a_model_is_declared_through_the_api_and_shown_by_the_estimate() -> None:
    trials, api, _ = a_platform()
    estimate = f"/flows/{a_discretionary_flow(trials, 'openrouter')}/trials/estimate"
    assert api.post_as("anna", estimate, PERIOD).json()["cutoff_warning"] == UNKNOWN_CUTOFF

    body = {"model": OPENROUTER_MODEL, "cutoff": "2027-01-01"}
    assert api.put_as("anna", "/model-cutoffs", body).status_code == 204

    answer = api.post_as("anna", estimate, {**PERIOD, "instructions": "prudenza"}).json()
    assert (answer["model"], answer["model_cutoff"], answer["cutoff_origin"], answer["potentially_tainted"]) == (
        OPENROUTER_MODEL,
        "2027-01-01",
        "utente",
        True,
    )
    assert api.put_as("anna", "/model-cutoffs", {"model": "nessuno", "cutoff": "2027-01-01"}).status_code == 422
    assert api.put_as("anna", "/model-cutoffs", {"model": OPENROUTER_MODEL, "cutoff": None}).status_code == 204
    assert api.post_as("anna", estimate, PERIOD).json()["model_cutoff"] is None


def test_a_trial_says_the_model_it_asks_and_whether_it_was_changed_for_it() -> None:
    trials, api, _ = a_platform()
    start = f"/flows/{a_discretionary_flow(trials, 'openrouter', 'anthropic')}/trials"

    saved = api.post_as("anna", start, {**PERIOD, "confirmed": True}).json()
    changed = api.post_as("anna", start, {**PERIOD, "confirmed": True, "model": ANTHROPIC_MODEL}).json()

    assert (saved["model"], saved["changed_model"]) == (OPENROUTER_MODEL, None)
    assert (changed["model"], changed["changed_model"]) == (ANTHROPIC_MODEL, ANTHROPIC_MODEL)

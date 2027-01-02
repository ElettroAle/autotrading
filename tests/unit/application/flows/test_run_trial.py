"""What makes a trial be refused before it is queued or fail while it runs (R4.2.1, R4.2.2)."""

from dataclasses import replace
from decimal import Decimal
from uuid import uuid4

import pytest

from autotrading.application.flows.duplicate_flow import DuplicateFlowCommand
from autotrading.application.flows.errors import (
    TrialAssetsRequiredError,
    TrialCapitalRequiredError,
    TrialNotConfirmedError,
    TrialNotFoundError,
)
from autotrading.application.flows.request_trial import RequestTrialCommand
from autotrading.domain.flows.trial import TrialChanges, TrialStatus
from tests.support.trials import FIRST_OCTOBER, THIRD_OCTOBER, Trials


def a_draft_of_alfa(trials: Trials) -> None:
    command = DuplicateFlowCommand(trials.add_flow().id)
    draft = trials.platform.use_cases_of("anna").duplicate_flow.execute(command)
    without_capital = replace(draft, configuration=replace(draft.configuration, allocated_capital=None))
    flows = trials.platform.flows.flows
    flows[flows.index(draft)] = without_capital


def test_a_draft_asks_the_virtual_capital_and_the_assets() -> None:
    trials = Trials()
    a_draft_of_alfa(trials)
    [_, draft] = trials.platform.flows.flows
    without_capital = trials.plan(flow=draft.name.value)
    with pytest.raises(TrialCapitalRequiredError):
        trials.request("anna", without_capital)
    with pytest.raises(TrialAssetsRequiredError):
        trials.request("anna", trials.plan(flow=draft.name.value, capital=Decimal(500)))


def test_a_trial_without_confirmation_is_refused_and_nothing_is_queued() -> None:
    trials = Trials()
    trials.add_flow()
    unconfirmed = RequestTrialCommand(trials.plan(), confirmed=False)
    with pytest.raises(TrialNotConfirmedError):
        trials.platform.use_cases_of("anna").request_trial.execute(unconfirmed)
    assert trials.platform.trials.trials == {}


def test_a_market_that_does_not_answer_fails_the_trial_with_the_reason() -> None:
    trials = Trials()
    trials.add_flow()
    trials.history.unavailable = True
    trial = trials.tried().trial
    assert trial.status is TrialStatus.FAILED
    assert trial.failure is not None
    assert "mercato finto fermo" in trial.failure


@pytest.mark.parametrize("assets", [("SOL", "BTC"), ("BTC", "SOL")])
def test_an_asset_not_quoted_fails_the_trial_naming_it(assets: tuple[str, ...]) -> None:
    trials = Trials()
    trials.add_flow()
    trial = trials.tried("anna", trials.plan(changes=TrialChanges(assets=assets))).trial
    assert trial.status is TrialStatus.FAILED
    assert trial.failure is not None
    assert "asset non quotato: SOL" in trial.failure


def test_a_period_without_a_candle_fails_the_trial() -> None:
    trials = Trials()
    trials.add_flow()
    trials.history.listed.update(BTC=THIRD_OCTOBER, ETH=THIRD_OCTOBER)
    trial = trials.tried().trial
    assert trial.status is TrialStatus.FAILED
    assert trial.failure is not None
    assert "nessuna candela" in trial.failure


def test_an_asset_listed_later_has_no_data_until_then_and_the_others_keep_theirs() -> None:
    trials = Trials()
    trials.add_flow()
    trials.history.listed.update(ETH=FIRST_OCTOBER)
    trials.history.drift.update(BTC=Decimal(5))
    trial = trials.tried().trial
    assert (trial.status, trial.cycles_done) == (TrialStatus.COMPLETED, 48)


def test_running_a_trial_no_longer_queued_does_nothing_and_an_unknown_one_is_not_found() -> None:
    trials = Trials()
    trials.add_flow()
    trial = trials.tried().trial
    trials.run_queue()
    assert trials.read(trial.id.value).trial == trial
    with pytest.raises(TrialNotFoundError):
        trials.read(uuid4())

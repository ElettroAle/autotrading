"""The trials in the ranking, in the list and read over a period (R4.2.4, ADR le-prove-in-classifica-su-richiesta)."""

from datetime import timedelta
from decimal import Decimal

from autotrading.application.flows.rank_flows import RankFlowsCommand
from autotrading.application.flows.read_trial import ReadTrialCommand
from autotrading.domain.flows.flow_ranking import FlowRanking
from autotrading.domain.flows.trial import TrialStatus
from tests.support.trials import FIRST_OCTOBER, THIRD_OCTOBER, Trials


def a_platform() -> Trials:
    trials = Trials()
    trials.history.drift.update(BTC=Decimal(5), ETH=Decimal("-0.5"))
    trials.add_flow()
    return trials


def ranked(trials: Trials, command: RankFlowsCommand) -> tuple[FlowRanking, ...]:
    return trials.platform.use_cases_of("anna").rank_flows.execute(command)


def test_a_completed_trial_is_ranked_with_the_figures_of_its_own_curve() -> None:
    trials = a_platform()
    view = trials.tried()
    [row] = ranked(trials, RankFlowsCommand(include_trials=True))
    assert view.statistics is not None
    assert row.trial is not None
    assert (row.trial_id, row.trial_since, row.trial_until) == (view.trial.id.value, FIRST_OCTOBER, THIRD_OCTOBER)
    # The whole trial: from the virtual money, as its detail and the list show it.
    capital, last = view.trial.terms.capital, view.results.equity[-1].snapshot.equity
    assert (row.flow_name, row.return_percent, row.max_drawdown_percent) == (
        "alfa",
        ((last - capital) / capital * 100).quantize(Decimal("0.01")),
        view.statistics.max_drawdown_percent,
    )
    [listed] = trials.platform.use_cases_of("anna").list_trials.execute()
    assert listed.statistics is not None
    assert row.return_percent == view.statistics.return_percent == listed.statistics.return_percent


def test_a_trial_is_not_ranked_unless_asked_and_completed() -> None:
    trials = a_platform()
    trials.request()
    assert ranked(trials, RankFlowsCommand(include_trials=True)) == ()
    trials.run_queue()
    assert ranked(trials, RankFlowsCommand()) == ()


def test_the_period_of_the_ranking_applies_to_the_curve_of_the_trial() -> None:
    trials = a_platform()
    trials.tried()
    last_hours = RankFlowsCommand("range", THIRD_OCTOBER - timedelta(hours=2), THIRD_OCTOBER, include_trials=True)
    [row] = ranked(trials, last_hours)
    [whole] = ranked(trials, RankFlowsCommand(include_trials=True))
    assert row.return_percent != whole.return_percent
    # A trial without points in the period does not appear.
    assert ranked(trials, RankFlowsCommand("24h", include_trials=True)) == ()


def test_the_list_carries_the_figures_of_a_completed_trial_only() -> None:
    trials = a_platform()
    view = trials.tried()
    trials.request()
    listed = trials.platform.use_cases_of("anna").list_trials.execute()
    figures = {each.trial.status: each.statistics for each in listed}
    assert figures == {TrialStatus.QUEUED: None, TrialStatus.COMPLETED: view.statistics}


def test_the_curve_of_a_period_is_measured_from_its_first_point_and_the_figures_from_the_whole_trial() -> None:
    trials = a_platform()
    whole = trials.tried()
    command = ReadTrialCommand(whole.trial.id.value, "range", THIRD_OCTOBER - timedelta(hours=2), THIRD_OCTOBER)
    view = trials.platform.use_cases_of("anna").read_trial.execute(command)
    assert len(view.results.equity) == 3
    assert view.curve.change_percent(view.results.equity[0].snapshot) == 0
    # ADR punti-dell-equity-curve-calcolati-una-volta-per-lettura: every point of the view reads the same curve.
    assert view.curve is view.curve
    assert view.statistics == whole.statistics
    assert view.results.positions == whole.results.positions

"""A trial with its period, terms and states (R4.2.1, ADR le-prove-sono-entita-proprie-del-contesto-flows)."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from autotrading.domain.flows.classic_strategy_setup import ClassicStrategySetup
from autotrading.domain.flows.cycle_start_time import CycleStartTime
from autotrading.domain.flows.errors import (
    TrialCapitalNotPositiveError,
    TrialIntervalTooShortError,
    TrialPeriodEmptyError,
    TrialPeriodNotPastError,
    TrialPeriodTooLongError,
    TrialPeriodUnavailableError,
    TrialSlippageOutOfRangeError,
    TrialStrategyNotClassicError,
)
from autotrading.domain.flows.flow_configuration import FlowConfiguration
from autotrading.domain.flows.selections import ModelSelection
from autotrading.domain.flows.strategy_kind import StrategyKind
from autotrading.domain.flows.trial import (
    TrialChanges,
    TrialId,
    TrialPeriod,
    TrialStatus,
    TrialTerms,
    trial_instants,
    trial_schedule,
)
from tests.support.trials import Trials

NOW = datetime(2026, 11, 2, tzinfo=UTC)
FIRST = datetime(2026, 10, 1, tzinfo=UTC)
THIRD = datetime(2026, 10, 3, tzinfo=UTC)


@pytest.fixture(scope="module")
def saved() -> FlowConfiguration:
    return Trials().add_flow().configuration


@pytest.mark.parametrize(
    ("since", "until", "error"),
    [
        (FIRST, NOW + timedelta(seconds=1), TrialPeriodNotPastError),
        (THIRD, THIRD, TrialPeriodEmptyError),
        (NOW - timedelta(days=181), NOW - timedelta(minutes=1), TrialPeriodTooLongError),
        (NOW - timedelta(hours=5001), NOW - timedelta(days=100), TrialPeriodUnavailableError),
    ],
)
def test_a_period_not_past_empty_too_long_or_no_longer_kept_is_refused(
    since: datetime, until: datetime, error: type[Exception]
) -> None:
    with pytest.raises(error):
        TrialPeriod(since, until).check(NOW)


def test_the_future_is_refused_saying_the_period_must_be_past() -> None:
    with pytest.raises(TrialPeriodNotPastError, match="il periodo del replay deve essere passato"):
        TrialPeriod(FIRST, NOW + timedelta(days=1)).check(NOW)


def test_180_days_up_to_now_are_accepted() -> None:
    TrialPeriod(NOW - timedelta(days=180), NOW).check(NOW)


def test_two_days_of_hourly_cycles_are_48_instants_without_the_end(saved: FlowConfiguration) -> None:
    period = TrialPeriod(FIRST, THIRD)
    instants = trial_instants(trial_schedule(saved, period), period)
    assert (len(instants), instants[0], instants[-1]) == (48, FIRST, THIRD - timedelta(hours=1))


def test_a_period_shorter_than_the_wait_for_the_first_cycle_has_none(saved: FlowConfiguration) -> None:
    daily = replace(saved, cycle_start_time=CycleStartTime(12, 30))
    period = TrialPeriod(FIRST, FIRST + timedelta(minutes=10))
    assert trial_instants(trial_schedule(daily, period), period) == ()


def test_an_interval_under_60_minutes_is_refused_with_the_reason() -> None:
    flow = Trials().add_flow(cycle_minutes=30)
    with pytest.raises(TrialIntervalTooShortError, match="60") as refused:
        trial_schedule(flow.configuration, TrialPeriod(FIRST, THIRD))
    assert refused.value.minutes == 60


def test_without_changes_the_trial_runs_the_saved_strategy(saved: FlowConfiguration) -> None:
    assert TrialChanges().setup(saved) == saved.assigned_classic_strategy


def test_a_parameter_written_goes_over_the_saved_ones_which_stay(saved: FlowConfiguration) -> None:
    setup = TrialChanges(parameters={"forti": "2"}).setup(saved)
    assert (setup.values["forti"], setup.values["periodo_ore"]) == (Decimal(2), Decimal(24))


def test_a_preset_chosen_again_starts_from_the_preset(saved: FlowConfiguration) -> None:
    preset = "14 giorni, 34 asset, 5 contro 5"
    assert TrialChanges(preset=preset).setup(saved) == ClassicStrategySetup.of("forza_relativa", {}, preset)


def test_another_strategy_starts_from_its_own_defaults(saved: FlowConfiguration) -> None:
    other = TrialChanges(classic_strategy="bassa_volatilita")
    assert other.setup(saved).strategy_key == "bassa_volatilita"


def test_a_flow_without_a_classic_strategy_is_not_tried_unless_one_is_given(saved: FlowConfiguration) -> None:
    discretionary = replace(
        saved, strategy_kind=StrategyKind.DISCRETIONARY, classic_strategy=None, model=ModelSelection("modello")
    )
    with pytest.raises(TrialStrategyNotClassicError):
        TrialChanges().setup(discretionary)


def test_the_configuration_of_a_trial_takes_the_changes_the_capital_and_leaves_the_saved_one(
    saved: FlowConfiguration,
) -> None:
    changed = TrialChanges(assets=("ETH",), parameters={"deboli": "0"}).configuration(saved, (), Decimal(900))
    assert (changed.assets, changed.allocated_capital, changed.model, changed.sources) == (
        ("ETH",),
        Decimal(900),
        None,
        (),
    )
    assert saved.assets == ("BTC", "ETH")


@pytest.mark.parametrize("capital", [Decimal(0), Decimal(-1), Decimal("NaN")])
def test_a_virtual_capital_not_positive_is_refused(capital: Decimal) -> None:
    with pytest.raises(TrialCapitalNotPositiveError):
        TrialTerms(capital)


@pytest.mark.parametrize("slippage", [Decimal(0), Decimal(100), Decimal("Infinity")])
def test_a_slippage_outside_0_and_100_is_refused(slippage: Decimal) -> None:
    with pytest.raises(TrialSlippageOutOfRangeError):
        TrialTerms(Decimal(100), slippage)


def test_the_default_slippage_is_a_tenth_of_a_percent() -> None:
    assert TrialTerms(Decimal(100)).slippage_percent == Decimal("0.1")


def test_only_a_trial_queued_or_running_is_open() -> None:
    assert [status.open for status in TrialStatus] == [True, True, False, False, False]


def test_identifiers_are_new() -> None:
    assert TrialId.new() != TrialId(uuid4())


def test_a_period_too_long_carries_the_longest_allowed() -> None:
    assert TrialPeriodTooLongError(180).days == 180


@pytest.mark.parametrize(
    ("until", "refused"),
    [(FIRST, TrialPeriodEmptyError), (FIRST + timedelta(days=181), TrialPeriodTooLongError)],
    ids=["empty", "too long"],
)
def test_a_period_that_cannot_be_never_exists(until: datetime, refused: type[Exception]) -> None:
    with pytest.raises(refused):
        TrialPeriod(FIRST, until)

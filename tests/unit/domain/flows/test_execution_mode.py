from dataclasses import replace

import pytest

from autotrading.domain.flows.configuration_difference import ConfigurationDifference, differences
from autotrading.domain.flows.cycle_interval import CycleInterval
from autotrading.domain.flows.errors import (
    LimitWaitAboveCycleIntervalError,
    LimitWaitBelowMinimumError,
    LimitWaitRequiredError,
    LimitWaitWithoutLimitExecutionError,
)
from autotrading.domain.flows.execution_mode import ExecutionMode, default_limit_wait_minutes
from autotrading.domain.flows.flow_configuration import FlowConfiguration
from autotrading.domain.flows.flow_strategy import FlowStrategy
from tests.support.flows import a_configuration

DAY = CycleInterval(1440)
HOUR = CycleInterval(60)


def at_limit(minutes: int | None, cycle_interval: CycleInterval = DAY) -> FlowConfiguration:
    return replace(
        a_configuration(), cycle_interval=cycle_interval, execution=ExecutionMode.LIMIT, limit_wait_minutes=minutes
    )


def test_the_user_reads_each_execution_in_their_words() -> None:
    assert [(mode.value, mode.label) for mode in ExecutionMode] == [("market", "a mercato"), ("limit", "a limite")]


def test_an_execution_at_market_takes_no_wait_whatever_is_given() -> None:
    assert (ExecutionMode.MARKET.wait_minutes(None, DAY), ExecutionMode.MARKET.wait_minutes(30, DAY)) == (None, None)


def test_an_execution_at_limit_without_a_wait_takes_240_minutes() -> None:
    assert ExecutionMode.LIMIT.wait_minutes(None, DAY) == 240


@pytest.mark.parametrize(("cycle_minutes", "wait"), [(60, 60), (240, 240), (239, 239), (241, 240)])
def test_the_default_wait_never_exceeds_the_cycle_interval(cycle_minutes: int, wait: int) -> None:
    assert ExecutionMode.LIMIT.wait_minutes(None, CycleInterval(cycle_minutes)) == wait


@pytest.mark.parametrize(("cycle_minutes", "wait"), [(60, 60), (1440, 240)])
def test_the_default_wait_of_a_cycle_interval_is_known_before_the_limit(cycle_minutes: int, wait: int) -> None:
    assert default_limit_wait_minutes(CycleInterval(cycle_minutes)) == wait


def test_an_execution_at_limit_keeps_the_wait_given() -> None:
    assert ExecutionMode.LIMIT.wait_minutes(30, DAY) == 30


def test_a_configuration_goes_at_market_without_a_wait_unless_given() -> None:
    configuration = a_configuration()

    assert (configuration.execution, configuration.limit_wait_minutes) == (ExecutionMode.MARKET, None)


@pytest.mark.parametrize(("minutes", "cycle_interval"), [(1, DAY), (1440, DAY), (60, HOUR)])
def test_a_wait_goes_from_one_minute_to_the_cycle_interval(minutes: int, cycle_interval: CycleInterval) -> None:
    assert at_limit(minutes, cycle_interval).limit_wait_minutes == minutes


@pytest.mark.parametrize("minutes", [0, -5])
def test_a_wait_below_one_minute_is_refused(minutes: int) -> None:
    with pytest.raises(LimitWaitBelowMinimumError, match=r"^il tempo di attesa è di almeno 1 minuto$") as refused:
        at_limit(minutes)

    assert refused.value.status_code == 422
    assert refused.value.details == {"field": "execution.limit_wait_minutes"}


@pytest.mark.parametrize(
    ("minutes", "cycle_interval", "reason"),
    [
        (1441, DAY, "il tempo di attesa non supera l'intervallo del ciclo: 1440 minuti"),
        (240, HOUR, "il tempo di attesa non supera l'intervallo del ciclo: 60 minuti"),
    ],
)
def test_a_wait_above_the_cycle_interval_is_refused(minutes: int, cycle_interval: CycleInterval, reason: str) -> None:
    with pytest.raises(LimitWaitAboveCycleIntervalError) as refused:
        at_limit(minutes, cycle_interval)

    assert str(refused.value) == reason
    assert refused.value.cycle_minutes == cycle_interval.minutes
    assert refused.value.details == {"field": "execution.limit_wait_minutes"}


def test_a_shorter_cycle_interval_is_refused_below_the_wait_in_force() -> None:
    with pytest.raises(LimitWaitAboveCycleIntervalError, match=r": 60 minuti$"):
        replace(at_limit(240), cycle_interval=HOUR)


def test_a_configuration_at_limit_always_has_its_wait() -> None:
    with pytest.raises(LimitWaitRequiredError, match=r"^l'esecuzione a limite richiede il tempo di attesa$") as refused:
        at_limit(None)

    assert refused.value.details == {"field": "execution.limit_wait_minutes"}


def test_a_configuration_at_market_never_has_a_wait() -> None:
    with pytest.raises(
        LimitWaitWithoutLimitExecutionError, match=r"^il tempo di attesa vale solo con l'esecuzione a limite$"
    ) as refused:
        replace(a_configuration(), limit_wait_minutes=30)

    assert refused.value.details == {"field": "execution.limit_wait_minutes"}


def test_the_comparison_of_two_versions_tells_the_execution_and_the_wait() -> None:
    before = replace(a_configuration(), cycle_interval=DAY)

    assert differences(before, at_limit(240)) == (
        ConfigurationDifference("esecuzione", "a mercato", "a limite"),
        ConfigurationDifference("tempo di attesa", "nessuno", "240 minuti"),
    )


def test_a_strategy_carries_the_execution_and_the_wait_to_its_draft() -> None:
    strategy = FlowStrategy.of(at_limit(90))
    draft = strategy.draft_configuration(1)

    assert (strategy.execution, strategy.limit_wait_minutes) == (ExecutionMode.LIMIT, 90)
    assert (draft.execution, draft.limit_wait_minutes) == (ExecutionMode.LIMIT, 90)


def test_a_strategy_goes_at_market_unless_it_says_otherwise() -> None:
    configuration = a_configuration()
    strategy = FlowStrategy(configuration.cycle_interval, configuration.model, (), "", configuration.risk_limits)

    assert (strategy.execution, strategy.limit_wait_minutes) == (ExecutionMode.MARKET, None)

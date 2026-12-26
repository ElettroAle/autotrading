"""R1.1.9: the start time of the cycles in the configuration of a flow, its strategy, its schedule and the comparison of
its versions (ADR orario-fisso-dei-cicli-sulla-griglia-dall-epoca)."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from autotrading.domain.flows.configuration_difference import ConfigurationDifference, differences
from autotrading.domain.flows.cycle_interval import CycleInterval
from autotrading.domain.flows.cycle_schedule import CycleSchedule
from autotrading.domain.flows.cycle_start_time import CycleStartTime
from autotrading.domain.flows.errors import CycleStartTimeIntervalError
from autotrading.domain.flows.flow_configuration import FlowConfiguration
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.flow_strategy import FlowStrategy
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.support.flows import a_configuration, a_flow

MIDNIGHT = CycleStartTime(0, 0)
ANCHOR = datetime(2026, 12, 15, 9, 10, tzinfo=UTC)


def with_start_time(minutes: int, start_time: CycleStartTime | None) -> FlowConfiguration:
    return replace(a_configuration(), cycle_interval=CycleInterval(minutes), cycle_start_time=start_time)


def test_a_configuration_has_no_start_time_unless_the_user_sets_one() -> None:
    assert a_configuration().cycle_start_time is None


@pytest.mark.parametrize("minutes", [15, 60, 240, 1440])
def test_a_configuration_takes_a_start_time_with_an_interval_that_divides_a_day(minutes: int) -> None:
    assert with_start_time(minutes, MIDNIGHT).cycle_start_time == MIDNIGHT


def test_a_configuration_refuses_a_start_time_with_an_interval_that_does_not_divide_a_day() -> None:
    with pytest.raises(CycleStartTimeIntervalError):
        with_start_time(50, MIDNIGHT)


def test_without_a_start_time_any_interval_is_taken() -> None:
    assert with_start_time(50, None).cycle_interval == CycleInterval(50)


def test_the_duration_of_an_interval_is_its_minutes() -> None:
    assert CycleInterval(240).duration == timedelta(hours=4)


def test_an_active_flow_plans_its_cycles_on_the_start_time_of_its_configuration() -> None:
    flow = a_flow(TenantId.new(), status=FlowStatus.ACTIVE, configuration=with_start_time(240, MIDNIGHT))

    schedule = flow.planned_schedule(ANCHOR)

    assert schedule == CycleSchedule(ANCHOR, timedelta(hours=4), MIDNIGHT)
    assert schedule.first == datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


def test_a_strategy_carries_the_start_time_to_its_draft() -> None:
    strategy = FlowStrategy.of(with_start_time(1440, MIDNIGHT))

    assert strategy.cycle_start_time == MIDNIGHT
    assert strategy.draft_configuration(1).cycle_start_time == MIDNIGHT


def test_the_comparison_lists_the_start_time_that_changed() -> None:
    before = with_start_time(1440, None)

    assert differences(before, with_start_time(1440, CycleStartTime(4, 30))) == (
        ConfigurationDifference("orario di partenza", "nessuno", "04:30 UTC"),
    )

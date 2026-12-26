"""R1.1.9: the cycles of a flow with a start time fall on its grid from the epoch, planned by the worker from the
configuration in force (ADR orario-fisso-dei-cicli-sulla-griglia-dall-epoca); a flow without one plans from its start
as before. The flow is the one of the domain, its schedule the one it plans, run by the executors of the worker.
"""

from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from autotrading.application.flows.read_next_cycle import ReadNextCycleCommand, ReadNextCycleUseCase
from autotrading.application.flows.run_cycle_on_demand import RunCycleOnDemandCommand, RunCycleOnDemandUseCase
from autotrading.domain.flows.cycle_interval import CycleInterval
from autotrading.domain.flows.cycle_record import CycleRecord
from autotrading.domain.flows.cycle_start_time import CycleStartTime
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_status import FlowStatus
from tests.fakes.cycles import TENANT
from tests.fakes.flow_repository import FlowStore, InMemoryFlowRepositoryAdapter, InMemoryFlowTimingAdapter
from tests.support.cycles import Cycles
from tests.support.flows import a_configuration, a_flow

scenarios(
    "E1-flussi-autonomi/F1.1-flussi-di-trading/R1.1.9-orario-fisso-dei-cicli/worker/R1.1.9-orario-fisso-dei-cicli.feature"
)

YEAR = 2026
# The day of the scenarios that name none.
DAY = datetime(YEAR, 12, 15, tzinfo=UTC)
TIME = r"(?P<time>\d\d:\d\d)"
FLOW = r'"(?P<flow>[^"]+)"'
# A flow runs a cycle on demand only while it is active: started earlier that day, when the scenario names no start.
EARLIER_START = "09:00"


def time_of(day: datetime, text: str) -> datetime:
    hours, minutes = (int(part) for part in text.split(":"))
    return day.replace(hour=hours, minute=minutes)


def day_of(text: str) -> datetime:
    day, month = (int(part) for part in text.split("/"))
    return datetime(YEAR, month, day, tzinfo=UTC)


class FixedTimes:
    """The flow of the scenario as the domain has it, its anchor as the database stamps it, and the worker that runs
    its cycles."""

    def __init__(self) -> None:
        self.cycles = Cycles()
        self.store = FlowStore()
        self.flow: Flow | None = None
        self.started_at: datetime | None = None
        self.on_demand: CycleRecord | None = None

    def configure(self, name: str, minutes: int, start_time: str | None) -> None:
        configuration = replace(
            a_configuration(),
            cycle_interval=CycleInterval(minutes),
            cycle_start_time=CycleStartTime.optional(start_time),
        )
        self.flow = a_flow(TENANT, name=name, status=FlowStatus.ACTIVE, configuration=configuration)
        self.store.flows.append(self.flow)
        self.cycles.add_flow(name, minutes, flow_id=self.flow.id.value)

    @property
    def planned(self) -> Flow:
        assert self.flow is not None
        return self.flow

    def start(self, instant: datetime) -> None:
        """The start stamps the anchor; the worker plans the flow from its configuration in force and ticks."""
        self.started_at = instant
        self.store.anchors[self.planned.id] = instant
        schedule = self.planned.planned_schedule(instant)
        assert schedule is not None
        self.cycles.flow(self.planned.name.value).schedule = schedule
        self.cycles.tick_at(instant)

    def run_on_demand(self, instant: datetime) -> None:
        self.cycles.clock.current = instant
        use_case = RunCycleOnDemandUseCase(
            InMemoryFlowRepositoryAdapter(self.store, TENANT),
            InMemoryFlowTimingAdapter(self.store, TENANT),
            self.cycles.clock,
            self.cycles.run_cycle().execute,
        )
        self.on_demand = use_case.execute(RunCycleOnDemandCommand(self.planned.id.value))

    def next_cycle(self) -> datetime | None:
        use_case = ReadNextCycleUseCase(
            InMemoryFlowRepositoryAdapter(self.store, TENANT),
            InMemoryFlowTimingAdapter(self.store, TENANT),
            self.cycles.clock.now,
        )
        return use_case.execute(ReadNextCycleCommand(self.planned.id))

    def planned_instants(self, name: str) -> list[datetime]:
        self.cycles.scheduler.settle()
        return [record.planned_at for record in self.cycles.records_of(name)]


@pytest.fixture
def fixed_times() -> Iterator[FixedTimes]:
    world = FixedTimes()
    yield world
    world.cycles.release()


# Given


@given(
    parsers.re(
        rf'^che "(?P<user>[^"]+)" ha il flusso {FLOW} con intervallo (?P<minutes>\d+) minuti e orario di partenza '
        rf"{TIME} UTC$"
    )
)
def flow_of_user_with_start_time(fixed_times: FixedTimes, user: str, flow: str, minutes: str, time: str) -> None:  # noqa: ARG001 - the user owns it
    fixed_times.configure(flow, int(minutes), time)


@given(parsers.re(rf"^che {FLOW} ha intervallo (?P<minutes>\d+) minuti e orario di partenza {TIME} UTC$"))
def flow_with_start_time(fixed_times: FixedTimes, flow: str, minutes: str, time: str) -> None:
    fixed_times.configure(flow, int(minutes), time)


@given(parsers.re(rf"^che {FLOW} ha intervallo (?P<minutes>\d+) minuti senza orario di partenza$"))
def flow_without_start_time(fixed_times: FixedTimes, flow: str, minutes: str) -> None:
    fixed_times.configure(flow, int(minutes), None)


# When


@when(parsers.re(rf'^"(?P<user>[^"]+)" avvia {FLOW} il (?P<day>\d\d/\d\d) alle {TIME} UTC$'))
def start_on_day(fixed_times: FixedTimes, user: str, flow: str, day: str, time: str) -> None:  # noqa: ARG001 - the user starts their own
    assert fixed_times.planned.name.value == flow
    fixed_times.start(time_of(day_of(day), time))


@when(parsers.re(rf'^"(?P<user>[^"]+)" avvia {FLOW} alle {TIME} UTC$'))
def start_at(fixed_times: FixedTimes, user: str, flow: str, time: str) -> None:  # noqa: ARG001 - the user starts their own
    assert fixed_times.planned.name.value == flow
    fixed_times.start(time_of(DAY, time))


@when(parsers.re(rf'^"(?P<user>[^"]+)" esegue subito un ciclo di {FLOW} alle {TIME} UTC$'))
def run_on_demand(fixed_times: FixedTimes, user: str, flow: str, time: str) -> None:  # noqa: ARG001 - the user asks for their own
    assert fixed_times.planned.name.value == flow
    fixed_times.start(time_of(DAY, EARLIER_START))
    fixed_times.run_on_demand(time_of(DAY, time))


# Then


@then(parsers.re(rf"^il primo ciclo di {FLOW} è il (?P<day>\d\d/\d\d) alle {TIME} UTC$"))
def first_cycle_on_day(fixed_times: FixedTimes, flow: str, day: str, time: str) -> None:
    first = time_of(day_of(day), time)
    assert fixed_times.planned_instants(flow) == []
    fixed_times.cycles.tick_at(first)
    assert fixed_times.cycles.record_planned(flow, first).planned_at == first
    assert fixed_times.planned_instants(flow) == [first]


@then(parsers.re(rf"^il successivo il (?P<day>\d\d/\d\d) alle {TIME} UTC$"))
def following_cycle_on_day(fixed_times: FixedTimes, day: str, time: str) -> None:
    following = time_of(day_of(day), time)
    name = fixed_times.planned.name.value
    fixed_times.cycles.tick_at(following - timedelta(minutes=1))
    assert len(fixed_times.planned_instants(name)) == 1
    fixed_times.cycles.tick_at(following)
    assert fixed_times.cycles.record_planned(name, following).planned_at == following


@then(parsers.re(rf"^il primo ciclo di {FLOW} è alle {TIME} UTC$"))
def first_cycle_at(fixed_times: FixedTimes, flow: str, time: str) -> None:
    first = time_of(DAY, time)
    assert fixed_times.planned_instants(flow) == []
    fixed_times.cycles.tick_at(first - timedelta(minutes=1))
    assert fixed_times.planned_instants(flow) == []
    fixed_times.cycles.tick_at(first)
    assert fixed_times.cycles.record_planned(flow, first).planned_at == first


@then(parsers.re(rf"^i cicli di {FLOW} partono dall'avvio come oggi$"))
def cycles_from_the_start(fixed_times: FixedTimes, flow: str) -> None:
    started_at = fixed_times.started_at
    assert started_at is not None
    assert fixed_times.cycles.record_planned(flow, started_at).planned_at == started_at
    following = started_at + timedelta(minutes=fixed_times.planned.configuration.cycle_interval.minutes)
    fixed_times.cycles.tick_at(following)
    assert fixed_times.cycles.record_planned(flow, following).planned_at == following


@then(parsers.re(rf"^il ciclo successivo di {FLOW} resta alle {TIME} UTC del giorno dopo$"))
def next_cycle_kept(fixed_times: FixedTimes, flow: str, time: str) -> None:
    following = time_of(DAY + timedelta(days=1), time)
    assert fixed_times.on_demand is not None
    assert fixed_times.on_demand.planned_at == fixed_times.cycles.clock.now()
    assert fixed_times.next_cycle() == following
    fixed_times.cycles.tick_at(following)
    assert fixed_times.cycles.record_planned(flow, following).planned_at == following

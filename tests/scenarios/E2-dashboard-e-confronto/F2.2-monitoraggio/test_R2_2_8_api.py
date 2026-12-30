"""R2.2.8: the detailed equity curve and the statistics, on the use cases the API builds with the fake adapters (ADR
curva-dell-equity-dettagliata-con-i-cicli-marcati).
"""

from dataclasses import dataclass, field, replace
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from autotrading.application.flows.rank_flows import RankFlowsCommand
from autotrading.application.flows.read_flow_equity import ReadFlowEquityCommand
from autotrading.application.flows.read_flow_statistics import ReadFlowStatisticsCommand
from autotrading.domain.flows.equity_curve import EquityPoint
from autotrading.domain.flows.equity_reading import EquityReading
from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.flow import Flow
from tests.fakes.equity_readings import InMemoryEquityReadingRepositoryAdapter
from tests.fakes.equity_snapshots import InMemoryEquitySnapshotRepositoryAdapter
from tests.support.flows import a_configuration, a_flow
from tests.support.platform import Platform

scenarios(
    "E2-dashboard-e-confronto/F2.2-monitoraggio/R2.2.8-equity-curve-piu-granulare/api/R2.2.8-equity-curve-piu-granulare.feature"
)

ZERO = Decimal(0)


@dataclass
class Curve:
    platform: Platform = field(default_factory=Platform)
    flow: Flow | None = None
    cycles: list[EquitySnapshot] = field(default_factory=list)
    points: tuple[EquityPoint, ...] = ()

    @property
    def read_flow(self) -> Flow:
        assert self.flow is not None
        return self.flow

    def add_flow(self) -> None:
        tenant_id = self.platform.tenant_of("anna")
        configuration = replace(a_configuration(), allocated_capital=Decimal(300))
        self.flow = a_flow(tenant_id, account_id=uuid4(), configuration=configuration)
        self.platform.flows.flows.append(self.flow)

    def record_cycles(self, equities: list[int], every: timedelta) -> None:
        flow = self.read_flow
        repository = InMemoryEquitySnapshotRepositoryAdapter(self.platform.equity_snapshots, flow.tenant_id)
        start = self.platform.now - every * len(equities)
        for index, equity in enumerate(equities):
            snapshot = EquitySnapshot(
                flow.id.value, start + every * index, Decimal(300), Decimal(equity - 300), ZERO, ZERO, ZERO
            )
            repository.record(snapshot)
            self.cycles.append(snapshot)

    def record_readings(self, count: int, every: timedelta, equity: int = 301) -> None:
        flow = self.read_flow
        start = self.platform.now - every * count
        InMemoryEquityReadingRepositoryAdapter(self.platform.equity_readings, flow.tenant_id).record(
            [EquityReading(flow.id.value, start + every * index, Decimal(equity)) for index in range(count)]
        )

    def results(self) -> tuple[object, object]:
        use_cases = self.platform.for_tenant(self.read_flow.tenant_id)
        statistics = use_cases.read_flow_statistics.execute(ReadFlowStatisticsCommand(self.read_flow.id.value))
        return statistics, use_cases.rank_flows.execute(RankFlowsCommand())


@pytest.fixture
def curve() -> Curve:
    return Curve()


@given(parsers.parse("un flusso con {cycles:d} punti di ciclo e {between:d} punti fra i cicli nel periodo scelto"))
def a_long_period(curve: Curve, cycles: int, between: int) -> None:
    curve.add_flow()
    curve.record_cycles([300] * cycles, timedelta(hours=1))
    curve.record_readings(between, timedelta(minutes=2))


@given(parsers.parse("un flusso con più di {cycles:d} cicli nel periodo scelto"))
def more_cycles_than_the_limit(curve: Curve, cycles: int) -> None:
    curve.add_flow()
    curve.record_cycles([300] * (cycles + 1), timedelta(minutes=15))
    curve.record_readings(50, timedelta(minutes=7))


@given("un flusso con valori registrati fra i cicli")
def values_between_the_cycles(curve: Curve) -> None:
    curve.add_flow()
    curve.record_cycles([310, 295, 305], timedelta(days=1))


@when("guardo l'equity curve")
def looks_at_the_curve(curve: Curve) -> None:
    use_cases = curve.platform.for_tenant(curve.read_flow.tenant_id)
    command = ReadFlowEquityCommand(curve.read_flow.id.value, detailed=True)
    curve.points = use_cases.read_flow_equity.execute(command).points


@then(parsers.parse("vedo al più {limit:d} punti"))
def at_most_the_limit(curve: Curve, limit: int) -> None:
    assert 0 < len(curve.points) <= limit, len(curve.points)
    assert any(not point.cycle for point in curve.points), "nessun punto fra i cicli"


@then("tutti i punti dei cicli sono presenti")
def every_cycle_is_there(curve: Curve) -> None:
    shown = [point.instant for point in curve.points if point.cycle]
    assert shown == [snapshot.planned_at for snapshot in curve.cycles]


@then("vedo tutti i punti dei cicli e nessun punto fra i cicli")
def only_the_cycles(curve: Curve) -> None:
    assert [point.instant for point in curve.points] == [snapshot.planned_at for snapshot in curve.cycles]
    assert all(point.cycle for point in curve.points)


@then("rendimento, perdita massima e classifica si calcolano come prima, sui valori dei cicli")
def the_results_do_not_change(curve: Curve) -> None:
    before = curve.results()
    # Values that would change the return and the maximum drawdown, were they counted.
    curve.record_readings(5, timedelta(hours=7), equity=10)
    curve.record_readings(5, timedelta(hours=5), equity=9000)

    assert curve.results() == before

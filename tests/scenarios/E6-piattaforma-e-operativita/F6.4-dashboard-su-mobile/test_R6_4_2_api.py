"""R6.4.2 on the use cases: the period that reaches now closes on the value of the flow read now, for the gain in the
period, the return of the statistics and the return of the ranking (Bug 849, ADR
periodo-chiuso-sul-valore-attuale-del-flusso). playwright-bdd runs the summary on the dashboard.
"""

from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from autotrading.application.flows.rank_flows import RankFlowsCommand
from autotrading.application.flows.read_flow_results import ReadFlowResultsCommand
from autotrading.application.flows.read_flow_statistics import ReadFlowStatisticsCommand
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_ranking import FlowRanking
from autotrading.domain.flows.flow_results import FlowResults
from autotrading.domain.flows.flow_return import FlowReturn
from autotrading.domain.flows.flow_statistics import FlowStatistics
from tests.support.flow_values import recorded_at, worth_now
from tests.support.flows import a_flow
from tests.support.platform import Platform
from tests.support.steps import quoted

scenarios(
    "E6-piattaforma-e-operativita/F6.4-dashboard-su-mobile/R6.4.2-riepilogo-dei-risultati-dei-flussi/api/R6.4.2-riepilogo-dei-risultati-dei-flussi.feature"
)

USER = "anna"
PERIODS = {"24 ore": "24h", "7 giorni": "7d"}
YESTERDAY = timedelta(days=1)
WITHIN_24_HOURS = timedelta(hours=2)
# A cycle older than the last 24 hours, worth more: it would move the gain if the period counted it.
BEFORE_24_HOURS = timedelta(days=3)
OLDER_VALUE = Decimal(1200)


def amount(text: str) -> Decimal:
    return Decimal(text.replace(",", ".").replace("+", ""))


@dataclass
class Summary:
    platform: Platform = field(default_factory=Platform)
    flows: dict[str, Flow] = field(default_factory=dict)
    last_value: Decimal = Decimal(0)
    results: FlowResults | None = None
    statistics: FlowStatistics | None = None
    ranking: tuple[FlowRanking, ...] = ()

    def flow(self, name: str) -> Flow:
        if name not in self.flows:
            created = a_flow(self.platform.tenant_of(USER), name=name)
            self.platform.flows.flows.append(created)
            self.flows[name] = created
        return self.flows[name]

    def choose(self, user: str, period: str) -> None:
        (flow,) = self.flows.values()
        use_cases = self.platform.use_cases_of(user)
        self.results = use_cases.read_flow_results.execute(ReadFlowResultsCommand(flow.id.value, period))
        self.statistics = use_cases.read_flow_statistics.execute(ReadFlowStatisticsCommand(flow.id.value, period))
        self.ranking = use_cases.rank_flows.execute(RankFlowsCommand(period))

    def shown_results(self) -> FlowResults:
        assert self.results is not None, "nessun periodo scelto"
        return self.results


@pytest.fixture
def summary() -> Summary:
    return Summary()


@given(quoted('che il flusso "{flow}" valeva {value} USDC al suo ultimo ciclo, ieri'))
def worth_at_the_last_cycle(summary: Summary, flow: str, value: str) -> None:
    summary.last_value = amount(value)
    recorded_at(summary.platform, summary.flow(flow), summary.platform.now - YESTERDAY, amount(value))


@given(quoted('che il flusso "{flow}" valeva {value} USDC al suo unico ciclo delle ultime 24 ore'))
def worth_at_the_only_cycle_of_the_day(summary: Summary, flow: str, value: str) -> None:
    created = summary.flow(flow)
    summary.last_value = amount(value)
    recorded_at(summary.platform, created, summary.platform.now - BEFORE_24_HOURS, OLDER_VALUE)
    recorded_at(summary.platform, created, summary.platform.now - WITHIN_24_HOURS, amount(value))


@given(quoted('che il flusso "{flow}" vale ora {value} USDC'))
def worth_now_step(summary: Summary, flow: str, value: str) -> None:
    worth_now(summary.platform, summary.flow(flow), amount(value))


@when(quoted('"{user}" sceglie il periodo "{period}"'))
def choose_period(summary: Summary, user: str, period: str) -> None:
    summary.choose(user, PERIODS[period])


@then(
    parsers.re(
        r"^guadagno nel periodo, rendimento delle statistiche e rendimento della classifica arrivano a "
        r"(?P<value>[\d,]+) USDC$"
    )
)
def every_measure_reaches_the_value_now(summary: Summary, value: str) -> None:
    now = amount(value)
    expected_return = FlowReturn(summary.last_value, now).percent
    assert summary.shown_results().period_gain == now - summary.last_value
    assert summary.statistics is not None
    assert summary.statistics.return_percent == expected_return
    (row,) = summary.ranking
    assert row.return_percent == expected_return


@then(parsers.re(r"^il guadagno nel periodo è (?P<gain>[+-]?[\d,]+) USDC$"))
def gain_in_the_period(summary: Summary, gain: str) -> None:
    assert summary.shown_results().period_gain == amount(gain)

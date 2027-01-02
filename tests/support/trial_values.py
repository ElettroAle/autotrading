"""The values the unit tests of the trials are built with: a classic flow, a trial of it and what it leaves."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from autotrading.application.flows.configure_trial import ConfigureTrialUseCase
from autotrading.application.flows.find_model import FindModelUseCase
from autotrading.application.flows.plan_trial import TrialPlanner
from autotrading.domain.flows.classic_strategy_setup import ClassicStrategySetup
from autotrading.domain.flows.cycle_interval import CycleInterval
from autotrading.domain.flows.cycle_record import CycleOutcome
from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_configuration import FlowConfiguration
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.strategy_kind import StrategyKind
from autotrading.domain.flows.trial import Trial, TrialChanges, TrialId, TrialPeriod, TrialSubject, TrialTerms
from autotrading.domain.flows.trial_results import TrialCycle, TrialEquity, TrialStep
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.flow_repository import FlowStore, InMemoryFlowRepositoryAdapter
from tests.fakes.model_catalog import InMemoryModelCatalogAdapter
from tests.fakes.model_cutoff_repository import InMemoryModelCutoffRepositoryAdapter
from tests.fakes.model_settings import FakeModelSettingsAdapter
from tests.fakes.strategy_sources import FakeStrategySourcesAdapter
from tests.support.flows import ANTHROPIC_MODEL, OPENROUTER_MODEL, a_configuration, a_flow, scenario_catalog

SINCE = datetime(2026, 10, 1, tzinfo=UTC)
UNTIL = datetime(2026, 10, 3, tzinfo=UTC)
# When the trials are asked for, after the period they replay.
ASKED = datetime(2026, 11, 2, 9, 0, tzinfo=UTC)
HOUR = timedelta(hours=1)
# One long on the strongest asset and no short, so a single asset is enough for the strategy.
ONE_STRONG: dict[str, str | None] = {"forti": "1", "deboli": "0", "quota": "10", "leva": "2"}


def a_classic_configuration(*, assets: tuple[str, ...] = ("BTC", "ETH")) -> FlowConfiguration:
    return replace(
        a_configuration(assets=assets, allocated_capital=Decimal(500)),
        cycle_interval=CycleInterval(60),
        strategy_kind=StrategyKind.CLASSIC,
        classic_strategy=ClassicStrategySetup.of("forza_relativa", ONE_STRONG, None),
        model=None,
    )


def a_trial(tenant_id: TenantId, *, requested_at: datetime = ASKED) -> Trial:
    return Trial(
        TrialId.new(),
        tenant_id,
        TrialSubject(FlowId.new(), "alfa", 2),
        TrialChanges(),
        TrialPeriod(SINCE, UNTIL),
        TrialTerms(Decimal(500)),
        60,
        48,
        requested_at,
    )


def a_snapshot(at: datetime, realized: str = "0", *, flow_id: FlowId | None = None) -> EquitySnapshot:
    zero = Decimal(0)
    flow = uuid4() if flow_id is None else flow_id.value
    return EquitySnapshot(flow, at, Decimal(500), Decimal(realized), zero, zero, zero)


def a_step(at: datetime, done: int, realized: str = "0") -> TrialStep:
    equity = TrialEquity(a_snapshot(at, realized), None)
    return TrialStep(TrialCycle(at, CycleOutcome.COMPLETED), equity, (), done)


def a_planner(tenant_id: TenantId, *flows: Flow) -> TrialPlanner:
    repository = InMemoryFlowRepositoryAdapter(FlowStore(), tenant_id)
    for flow in flows:
        repository.add(flow)
    models = InMemoryModelCatalogAdapter(scenario_catalog())
    configure = ConfigureTrialUseCase(
        FakeStrategySourcesAdapter(), FakeModelSettingsAdapter(OPENROUTER_MODEL, ANTHROPIC_MODEL)
    )
    return TrialPlanner(tenant_id, repository, configure, FindModelUseCase({"models": models}), lambda: ASKED)


def a_classic_flow(tenant_id: TenantId, configuration: FlowConfiguration | None = None) -> Flow:
    return a_flow(tenant_id, configuration=configuration or a_classic_configuration())


def no_cutoffs() -> InMemoryModelCutoffRepositoryAdapter:
    """A tenant that declared no cutoff."""
    return InMemoryModelCutoffRepositoryAdapter({}, TenantId.new())

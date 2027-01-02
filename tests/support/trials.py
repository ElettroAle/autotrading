"""The trials of the flows as the platform of the scenarios runs them: the worker composes each simulation with the
very function of the composition root, on the platform's flows and trials and on a past market the test decides.
"""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from functools import partial
from uuid import UUID

from autotrading.adapters.outbound.hyperliquid.exchange import MARGIN_CURRENCY as HYPERLIQUID_SETTLEMENT_CURRENCY
from autotrading.application.flows.configure_trial import ConfigureTrialUseCase
from autotrading.application.flows.create_flow import StrategyRequest
from autotrading.application.flows.list_trial_cycles import ListTrialCyclesCommand
from autotrading.application.flows.load_trial_history import LoadTrialHistoryUseCase
from autotrading.application.flows.modify_flow import ModifyFlowCommand
from autotrading.application.flows.plan_trial import PlanTrialCommand
from autotrading.application.flows.read_trial import ReadTrialCommand, TrialView
from autotrading.application.flows.request_trial import RequestTrialCommand
from autotrading.application.flows.requeue_interrupted_trials import RequeueInterruptedTrialsUseCase
from autotrading.application.flows.run_queued_trials import RunQueuedTrialsUseCase, TrialQueueOfTenant
from autotrading.application.flows.run_trial import RunTrialUseCase, TrialRunServices
from autotrading.application.flows.select_model import SelectModelUseCase
from autotrading.application.flows.select_source import SelectSourceUseCase
from autotrading.application.flows.select_strategy_sources import SelectStrategySourcesUseCase
from autotrading.application.sources.list_sources import ListSourcesUseCase
from autotrading.bootstrap import trial_simulation
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.trial import Trial, TrialChanges, TrialId
from autotrading.domain.flows.trial_results import TrialCycle, TrialStep
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.flow_repository import InMemoryFlowRepositoryAdapter
from tests.fakes.model_call import FakeModelCallAdapter
from tests.fakes.model_catalog import InMemoryModelCatalogAdapter
from tests.fakes.model_gateway import FakeModelGatewayAdapter
from tests.fakes.pause import FakePauseAdapter
from tests.fakes.provider_keys import FakeProviderKeyOpenerAdapter, InMemoryProviderKeyRepositoryAdapter
from tests.fakes.sentiment_history import FakeSentimentHistoryAdapter
from tests.fakes.source_credentials import InMemorySourceCredentialsRepositoryAdapter
from tests.fakes.source_readers import InMemorySampleRepositoryAdapter
from tests.fakes.trial_market_history import FakeTrialMarketHistoryAdapter
from tests.fakes.trial_repository import InMemoryTrialRepositoryAdapter, TrialStore
from tests.support.classic_strategy_steps import classic_command, classic_platform, flow_named
from tests.support.platform import Platform

# The scenarios of R4.2 happen after the period they replay.
NOW = datetime(2026, 11, 2, 9, 0, tzinfo=UTC)
FIRST_OCTOBER = datetime(2026, 10, 1, tzinfo=UTC)
THIRD_OCTOBER = datetime(2026, 10, 3, tzinfo=UTC)
# The relative strength over 24 hours: one long on the strongest of two assets, one short on the weakest.
PARAMETERS: dict[str, str | None] = {
    "periodo_ore": "24",
    "forti": "1",
    "deboli": "1",
    "quota": "10",
    "leva": "2",
    "stop_loss": "25",
    "take_profit": None,
}


def ignore_step(trial: Trial) -> None:
    """Nothing happens while a trial runs."""


@dataclass
class Trials:
    platform: Platform = field(default_factory=classic_platform)
    history: FakeTrialMarketHistoryAdapter = field(default_factory=FakeTrialMarketHistoryAdapter)
    now: datetime = NOW
    # The model of the trials that decide with the agent, the values the real cycles recorded and the past of the
    # sentiment.
    model: FakeModelCallAdapter = field(default_factory=FakeModelCallAdapter)
    samples: InMemorySampleRepositoryAdapter = field(default_factory=InMemorySampleRepositoryAdapter)
    sentiment: FakeSentimentHistoryAdapter = field(default_factory=FakeSentimentHistoryAdapter)
    # What happens while a trial runs, each time it saves a step.
    on_step: Callable[[Trial], None] = ignore_step

    def __post_init__(self) -> None:
        self.platform.now = self.now

    def add_flow(
        self,
        user: str = "anna",
        name: str = "alfa",
        *,
        versions: int = 1,
        assets: tuple[str, ...] = ("BTC", "ETH"),
        parameters: dict[str, str | None] | None = None,
        cycle_minutes: int = 60,
    ) -> Flow:
        command = classic_command(self.platform, user, name, parameters or PARAMETERS, assets=assets)
        command = replace(command, cycle_minutes=cycle_minutes)
        flow = self.platform.use_cases_of(user).create_flow.execute(command)
        for version in range(2, versions + 1):
            change = ModifyFlowCommand(flow.id, strategy=StrategyRequest(parameters={"quota": str(10 + version)}))
            flow = self.platform.use_cases_of(user).modify_flow.execute(change)
        return flow

    def flow(self, user: str, name: str) -> Flow:
        return flow_named(self.platform, user, name)

    def plan(
        self,
        user: str = "anna",
        flow: str = "alfa",
        *,
        since: datetime = FIRST_OCTOBER,
        until: datetime = THIRD_OCTOBER,
        changes: TrialChanges | None = None,
        capital: Decimal | None = None,
        slippage_percent: Decimal | None = None,
    ) -> PlanTrialCommand:
        flow_id = self.flow(user, flow).id.value
        return PlanTrialCommand(flow_id, since, until, changes or TrialChanges(), capital, slippage_percent)

    def request(self, user: str = "anna", plan: PlanTrialCommand | None = None) -> Trial:
        command = RequestTrialCommand(plan or self.plan(user), confirmed=True)
        return self.platform.use_cases_of(user).request_trial.execute(command)

    def run_queue(self) -> None:
        """One round of the queue of the worker."""
        RunQueuedTrialsUseCase(self.platform.tenants, self._queue_of).execute()

    def restart_worker(self) -> None:
        RequeueInterruptedTrialsUseCase(self.platform.tenants, self._queue_of).execute()

    def tried(self, user: str = "anna", plan: PlanTrialCommand | None = None) -> TrialView:
        trial = self.request(user, plan)
        self.run_queue()
        return self.read(trial.id.value, user)

    def read(self, trial_id: UUID, user: str = "anna") -> TrialView:
        return self.platform.use_cases_of(user).read_trial.execute(ReadTrialCommand(trial_id))

    def cycles(self, trial_id: UUID, user: str = "anna", page: int = 1) -> tuple[TrialCycle, ...]:
        command = ListTrialCyclesCommand(trial_id, page)
        return self.platform.use_cases_of(user).list_trial_cycles.execute(command)

    def _queue_of(self, tenant_id: TenantId) -> TrialQueueOfTenant:
        trials = _ObservedTrials(self.platform.trials, tenant_id, self)
        catalog = ListSourcesUseCase(self.platform.source_systems)
        credentials = InMemorySourceCredentialsRepositoryAdapter(self.platform.source_credentials, tenant_id)
        provider_keys = InMemoryProviderKeyRepositoryAdapter(self.platform.provider_keys, tenant_id)
        models = InMemoryModelCatalogAdapter(self.platform.model_catalog)
        installation = (
            catalog,
            self.platform.source_systems,
            {"models": FakeModelGatewayAdapter(models, self.model)},
            FakeProviderKeyOpenerAdapter(self.platform.key_vault),
            "dev",
            self.sentiment,
            FakePauseAdapter(),
        )
        services = TrialRunServices(
            InMemoryFlowRepositoryAdapter(self.platform.flows, tenant_id),
            ConfigureTrialUseCase(
                SelectStrategySourcesUseCase(catalog, SelectSourceUseCase(catalog, credentials)),
                SelectModelUseCase({"models": models}, provider_keys),
            ),
            LoadTrialHistoryUseCase(self.history),
            partial(trial_simulation, installation, (provider_keys, self.samples)),
            lambda: self.now,
            HYPERLIQUID_SETTLEMENT_CURRENCY,
        )
        return TrialQueueOfTenant(trials, RunTrialUseCase(trials, services).execute)


class _ObservedTrials(InMemoryTrialRepositoryAdapter):
    """The trials of the fake, telling the test each time a step is saved."""

    def __init__(self, store: TrialStore, tenant_id: TenantId, observer: Trials) -> None:
        super().__init__(store, tenant_id)
        self._observer = observer

    def record(self, trial_id: TrialId, step: TrialStep) -> bool:
        recorded = super().record(trial_id, step)
        if recorded:
            self._observer.on_step(self.get(trial_id))
        return recorded


def hours(count: int) -> timedelta:
    return timedelta(hours=count)

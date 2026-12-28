"""The use cases on the drafts of one tenant on the fake adapters, for the unit tests (R2.4.1)."""

from dataclasses import replace
from decimal import Decimal
from uuid import uuid4

from autotrading.application.flows.change_flow_status import ChangeFlowStatusCommand, ChangeFlowStatusUseCase
from autotrading.application.flows.create_flow import FlowChecks
from autotrading.application.flows.duplicate_flow import DuplicateFlowCommand, DuplicateFlowUseCase
from autotrading.application.flows.modify_flow import ModifyFlowCommand, ModifyFlowUseCase
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_action import FlowAction
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.account_activity import FakeAccountActivityAdapter
from tests.fakes.alert_repository import InMemoryAlertRepositoryAdapter
from tests.fakes.flow_account import FakeFlowAccountAdapter
from tests.fakes.flow_repository import FlowStore, InMemoryFlowRepositoryAdapter
from tests.fakes.markets import FakeMarketsAdapter
from tests.fakes.model_settings import FakeModelSettingsAdapter
from tests.fakes.running_verifications import InMemoryRunningVerificationsAdapter
from tests.fakes.source_settings import FakeSourceSettingsAdapter
from tests.fakes.strategy_sources import FakeStrategySourcesAdapter
from tests.fakes.verification_run_repository import RunningVerifications
from tests.fakes.waiting_order_runs import FakeWaitingOrdersAdapter
from tests.support.asset_removal import AssetRemoval
from tests.support.flows import OPENROUTER_MODEL, a_configuration, a_flow
from tests.support.source_selections import a_source


class Drafts:
    """The use cases on the drafts of one tenant, on the fake adapters."""

    def __init__(self) -> None:
        self.tenant_id = TenantId.new()
        self.store = FlowStore()
        self.repository = InMemoryFlowRepositoryAdapter(self.store, self.tenant_id)
        self.accounts = FakeFlowAccountAdapter()
        self.account_id = uuid4()
        self.accounts.add(self.account_id, Decimal(1000))
        self.markets = FakeMarketsAdapter()
        checks = FlowChecks(
            self.accounts.ports(),
            {"Hyperliquid": self.markets},
            FakeModelSettingsAdapter(OPENROUTER_MODEL),
            FakeSourceSettingsAdapter("indicatori"),
            FakeStrategySourcesAdapter(),
        )
        self.running_verifications: RunningVerifications = set()
        verifications = InMemoryRunningVerificationsAdapter(self.running_verifications)
        self.duplicate = DuplicateFlowUseCase(self.repository)
        self.activity = FakeAccountActivityAdapter()
        self.removal = AssetRemoval(self.repository, self.activity)
        self.modify = ModifyFlowUseCase(self.repository, checks, self.removal.ports)
        self.change_status = ChangeFlowStatusUseCase(
            self.repository,
            verifications,
            self.accounts.ports(),
            InMemoryAlertRepositoryAdapter({}, self.tenant_id),
            FakeWaitingOrdersAdapter(),
        )

    def original(self, name: str = "alfa", assets: tuple[str, ...] = ("BTC",), capital: int = 100) -> Flow:
        configuration = replace(
            a_configuration(assets=assets, allocated_capital=Decimal(capital)),
            sources=(a_source("indicatori", 2),),
        )
        flow = a_flow(self.tenant_id, name=name, account_id=self.account_id, configuration=configuration)
        self.repository.add(flow)
        return flow

    def draft(self) -> Flow:
        return self.duplicate.execute(DuplicateFlowCommand(self.original().id))

    def assigned_draft(self, assets: tuple[str, ...] = ("ETH",), capital: int = 200) -> Flow:
        """The copy with the assets chosen in its configuration and the capital the test sets."""
        command = ModifyFlowCommand(self.draft().id, allocated_capital=Decimal(capital), assets=assets)
        return self.modify.execute(command)

    def start(self, flow: Flow) -> Flow:
        return self.change_status.execute(ChangeFlowStatusCommand(flow.id, FlowAction.START))

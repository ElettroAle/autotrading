from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from autotrading.domain.flows.cycle_schedule import CycleSchedule
from autotrading.domain.flows.errors import (
    AccountNotChangeableError,
    ArchivedFlowNotModifiableError,
    ArchiveOnlyStoppedError,
    CapitalNotChangeableError,
    FlowAssignmentMissingError,
    FlowCommandNotAllowedError,
)
from autotrading.domain.flows.flow_action import FlowAction
from autotrading.domain.flows.flow_configuration import FlowConfiguration
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.flow_name import FlowName
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.flow_strategy import FlowStrategy
from autotrading.domain.tenancy.tenant_id import TenantId
from autotrading.domain.tenancy.tenant_owned import TenantOwned

FIRST_VERSION = 1
COPY_SUFFIX = " (copia)"
ACCOUNT = "conto"
ALLOCATED_CAPITAL = "capitale allocato"
ASSETS = "asset"
ARCHIVABLE = frozenset({FlowStatus.STOPPED, FlowStatus.DRAFT})


@dataclass(frozen=True, slots=True)
class Flow(TenantOwned):
    """An agent trading on one account of the tenant, with the configuration version in force (R1.1.1).

    A draft may lack account, allocated capital and assets; they are required in every status the draft reaches by
    starting (ADR 0124, ADR bozza-configurata-dall-editor-e-duplica-con-conto).
    """

    id: FlowId
    tenant_id: TenantId
    account_id: UUID | None
    name: FlowName
    status: FlowStatus
    configuration: FlowConfiguration

    def __post_init__(self) -> None:
        missing = self.missing_assignment
        if self.status.holds_account and missing:
            raise FlowAssignmentMissingError(missing)

    @classmethod
    def created(cls, tenant_id: TenantId, account_id: UUID, name: FlowName, configuration: FlowConfiguration) -> Flow:
        """A new flow is stopped: it runs no cycle until the user starts it."""
        return cls(FlowId.new(), tenant_id, account_id, name, FlowStatus.STOPPED, configuration)

    @classmethod
    def drafted(cls, tenant_id: TenantId, name: FlowName, strategy: FlowStrategy) -> Flow:
        """A new draft with the strategy alone and its own history from version 1 (ADR 0124, ADR 0140)."""
        return cls(FlowId.new(), tenant_id, None, name, FlowStatus.DRAFT, strategy.draft_configuration(FIRST_VERSION))

    @property
    def missing_assignment(self) -> tuple[str, ...]:
        """What a draft still lacks before it can start, in the order the user assigns it (ADR 0124)."""
        parts = (
            (ACCOUNT, self.account_id is None),
            (ALLOCATED_CAPITAL, self.configuration.allocated_capital is None),
            (ASSETS, self.configuration.assets_required and not self.configuration.assets),
        )
        return tuple(part for part, missing in parts if missing)

    @property
    def missing_before_start(self) -> tuple[str, ...]:
        """What the start still waits for: only a draft lacks its assignment.

        ADR mancanze-della-bozza-dichiarate-dall-api.
        """
        if self.status is not FlowStatus.DRAFT:
            return ()
        return self.missing_assignment

    @property
    def assigned_account_id(self) -> UUID:
        """The account of a flow that has one: every flow out of draft (ADR 0124)."""
        if self.account_id is None:
            raise FlowAssignmentMissingError((ACCOUNT,))
        return self.account_id

    def duplicated(self) -> Flow:
        """A new draft with the strategy, the account and the capital of the version in force, its own history and no
        asset: two flows of one account never share an asset (R2.4.1, RF-02.05, ADR
        bozza-configurata-dall-editor-e-duplica-con-conto)."""
        name = FlowName(self.name.value + COPY_SUFFIX)
        draft = Flow.drafted(self.tenant_id, name, FlowStrategy.of(self.configuration))
        return draft.with_assignment(self.account_id, self.configuration.allocated_capital)

    def with_assignment(self, account_id: UUID | None, capital: Decimal | None) -> Flow:
        """The flow with the account and the capital sent, None keeping its own, in the same version.

        A draft takes any of them, even one alone (ADR bozza-configurata-dall-editor-e-duplica-con-conto); a flow out of
        draft keeps its account (R1.1.1) and changes its capital only with the command of the capital (R1.1.7).
        """
        account = self.account_id if account_id is None else account_id
        allocated = self.configuration.allocated_capital if capital is None else capital
        if self.status is not FlowStatus.DRAFT:
            self._require_assignment_kept(account, allocated)
            return self
        return replace(self, account_id=account, configuration=replace(self.configuration, allocated_capital=allocated))

    def renamed(self, name: FlowName) -> Flow:
        """The flow with another name: the name is not part of the strategy, so the version stays (Bug 558)."""
        self.require_modifiable()
        return replace(self, name=name)

    def _require_assignment_kept(self, account_id: UUID | None, capital: Decimal | None) -> None:
        if account_id != self.account_id:
            raise AccountNotChangeableError
        if capital != self.configuration.allocated_capital:
            raise CapitalNotChangeableError

    def planned_schedule(self, anchor: datetime | None) -> CycleSchedule | None:
        """The cycles of the flow from its last start or resume, one every interval of its configuration, on the grid of
        its start time if it has one; only an active flow stamped with its anchor plans any (R1.2.1, R1.7.3, R1.1.9).
        """
        configuration = self.configuration
        return CycleSchedule.planned(
            self.status.runs_cycles, anchor, configuration.cycle_interval.duration, configuration.cycle_start_time
        )

    @property
    def model_provider(self) -> str | None:
        """The provider of the model of the flow; None for a flow that decides without a model (R7.1.1)."""
        model = self.configuration.model
        return None if model is None else model.name.partition("/")[0]

    def holds(self, account_id: UUID, asset: str) -> bool:
        """An active or paused flow keeps its asset on its account: nothing else may trade it there (ADR 0075).

        A stopped flow runs no cycle, so it leaves the asset free.
        """
        return self.account_id == account_id and self.status.not_stopped and self.configuration.covers(asset)

    def held[T](self, positions: Iterable[T], asset_of: Callable[[T], str]) -> tuple[T, ...]:
        """The positions of the account that belong to the flow: those on its assets, while it holds the account.

        A flow that does not hold its account has none: whoever takes its assets after it was archived trades them for
        itself (ADR 0124, ADR conto-riletto-e-stato-dopo-lo-stop-e-l-archiviazione-del-flusso).
        """
        if not self.status.holds_account:
            return ()
        return self.configuration.held(positions, asset_of)

    def belongs_to(self, account_id: UUID) -> bool:
        """Assigned to the account and out of draft: a draft takes nothing on its account until it starts (ADR 0124)."""
        return self.account_id == account_id and self.status is not FlowStatus.DRAFT

    def runs_on(self, account_id: UUID) -> bool:
        """An active or paused flow runs on its account: removing the account stops it first (R1.1.8)."""
        return self.account_id == account_id and self.status.not_stopped

    def archivable_on(self, account_id: UUID) -> bool:
        """A stopped flow of the account, or a draft assigned to it, is archived with the account (R1.1.8)."""
        return self.account_id == account_id and self.status in ARCHIVABLE

    def after(self, command: FlowAction) -> Flow:
        """The flow in the status the command leads to, when the command starts from its status (R1.1.4, R1.1.5)."""
        if self.status not in command.starts_from:
            raise FlowCommandNotAllowedError(command.value, self.status.value)
        return replace(self, status=command.leads_to)

    def archived(self) -> Flow:
        """Archiving is final, and only a stopped flow or a draft has no position left to manage (R1.1.6)."""
        if self.status not in ARCHIVABLE:
            raise ArchiveOnlyStoppedError
        return replace(self, status=FlowStatus.ARCHIVED)

    def require_modifiable(self) -> None:
        if self.status == FlowStatus.ARCHIVED:
            raise ArchivedFlowNotModifiableError

    def reconfigured(self, configuration: FlowConfiguration) -> Flow:
        """The flow with the configuration as its next version; the previous ones stay as they are (R1.1.3)."""
        self.require_modifiable()
        return replace(self, configuration=replace(configuration, version=self.configuration.version + 1))

    def with_capital(self, capital: Decimal) -> Flow:
        """The flow with another allocated capital as its next version: a cycle under way keeps its own (R1.1.7)."""
        return self.reconfigured(replace(self.configuration, allocated_capital=capital))


def holder_of(flows: Iterable[Flow], account_id: UUID, asset: str) -> str | None:
    """The name of the flow that holds the asset on the account, if one does (ADR 0075)."""
    holder = next((flow for flow in flows if flow.holds(account_id, asset)), None)
    if holder is None:
        return None
    return holder.name.value

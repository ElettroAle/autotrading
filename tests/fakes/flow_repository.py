"""Fake of the repository of the flows: the database of every tenant, bound to one per request."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from autotrading.application.agent.ports import ModelUse
from autotrading.application.flows.errors import FlowNameInUseError, FlowNotFoundError, FlowVersionNotFoundError
from autotrading.application.flows.ports import FlowVersion
from autotrading.application.tenancy.errors import CrossTenantAccessError
from autotrading.domain.accounts.account_id import AccountId
from autotrading.domain.flows.asset_universe import UniverseUpdate
from autotrading.domain.flows.capital_change import CapitalChange
from autotrading.domain.flows.flow import Flow, holder_of
from autotrading.domain.flows.flow_configuration import FlowConfiguration
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.flow_name import FlowName
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.flow_timing import FlowTiming
from autotrading.domain.flows.free_capital import allocated_capital_of_account
from autotrading.domain.flows.openings_suspension import OpeningsStatus
from autotrading.domain.flows.statistics_period import TimeWindow
from autotrading.domain.tenancy.tenant_id import TenantId


class FlowStore:
    """The flows of every tenant with the version in force, and every version, as the database holds them."""

    def __init__(self) -> None:
        self.flows: list[Flow] = []
        self.pause_reasons: dict[FlowId, str] = {}
        self.anchors: dict[FlowId, datetime] = {}
        # As the trigger of the database: the first start is stamped once, a resume never moves it.
        self.first_starts: dict[FlowId, datetime] = {}
        self.versions: dict[FlowId, list[FlowConfiguration]] = {}
        self.capital_changes: dict[FlowId, list[CapitalChange]] = {}
        # Beside the flow as in its row: the suspension of its openings for maximum loss and their last resume (R3.2.2).
        self.openings: dict[FlowId, OpeningsStatus] = {}
        # As the default of the database: a version is stamped with the time it is saved, here the one the test sets.
        self.now = datetime(2026, 1, 1, tzinfo=UTC)
        self.created_at: dict[tuple[FlowId, int], datetime] = {}
        # The updates of the automatic universes, oldest first: the latest gives its assets to the flow (R7.2.4).
        self.universes: dict[FlowId, list[UniverseUpdate]] = {}

    def save_version(self, flow: Flow) -> None:
        self.versions.setdefault(flow.id, []).append(flow.configuration)
        self.created_at[flow.id, flow.configuration.version] = self.now

    def of(self, tenant_id: TenantId) -> list[Flow]:
        return [flow for flow in self.flows if flow.tenant_id == tenant_id]


class InMemoryFlowRepositoryAdapter:
    """Bound to one tenant, like the real adapter under row level security."""

    def __init__(self, store: FlowStore, tenant_id: TenantId) -> None:
        self._store = store
        self._tenant_id = tenant_id

    def flow_on(self, account_id: UUID, asset: str) -> str | None:
        return holder_of(self.list(), account_id, asset)

    def list(self) -> list[Flow]:
        return self._store.of(self._tenant_id)

    def name_in_use(self, name: FlowName) -> bool:
        return any(flow.name == name and flow.status != FlowStatus.ARCHIVED for flow in self.list())

    def add(self, flow: Flow) -> None:
        if flow.tenant_id != self._tenant_id:
            raise CrossTenantAccessError
        if self.name_in_use(flow.name):
            raise FlowNameInUseError
        self._store.flows.append(flow)
        self._store.save_version(flow)

    def exists(self, flow_id: UUID) -> bool:
        return any(flow.id.value == flow_id for flow in self.list())

    def model_uses(self) -> tuple[ModelUse, ...]:
        return tuple(
            ModelUse(flow.name.value, provider, flow.status.not_stopped)
            for flow in self.list()
            if (provider := flow.model_provider) is not None
        )

    def allocated_capital(self, account_id: AccountId) -> Decimal:
        return allocated_capital_of_account(account_id.value, self.list())

    def get(self, flow_id: FlowId) -> Flow:
        flow = next((flow for flow in self.list() if flow.id == flow_id), None)
        if flow is None:
            raise FlowNotFoundError
        return flow

    def version(self, flow_id: FlowId, number: int) -> FlowConfiguration:
        self.get(flow_id)
        configuration = next((each for each in self._store.versions[flow_id] if each.version == number), None)
        if configuration is None:
            raise FlowVersionNotFoundError(number)
        return configuration

    def versions(self, flow_id: FlowId) -> tuple[FlowVersion, ...]:
        self.get(flow_id)
        numbers = sorted((each.version for each in self._store.versions[flow_id]), reverse=True)
        return tuple(FlowVersion(number, self._store.created_at[flow_id, number]) for number in numbers)

    def change_status(self, flow: Flow) -> None:
        self._replace(replace(self.get(flow.id), status=flow.status))

    def rename(self, flow: Flow) -> None:
        current = self.get(flow.id)
        if any(
            each.name == flow.name and each.id != flow.id and each.status != FlowStatus.ARCHIVED for each in self.list()
        ):
            raise FlowNameInUseError
        self._replace(replace(current, name=flow.name))

    def add_version(self, flow: Flow) -> None:
        self._replace(replace(self.get(flow.id), configuration=flow.configuration))
        self._store.save_version(flow)

    def add_capital_change(self, flow: Flow, change: CapitalChange) -> None:
        if change.new != change.previous:
            self.add_version(flow)
        self._store.capital_changes.setdefault(flow.id, []).append(change)

    def capital_changes_of(self, flow_ids: Iterable[FlowId]) -> Mapping[FlowId, tuple[CapitalChange, ...]]:
        # As the identity of the rows of the database: of two changes of a flow at one instant, the earlier saved first.
        changes: dict[FlowId, tuple[CapitalChange, ...]] = {}
        for change in sorted(self._changes_within(flow_ids, TimeWindow()), key=lambda change: change.changed_at):
            changes[change.flow_id] = (*changes.get(change.flow_id, ()), change)
        return changes

    def add_assignment(self, flow: Flow) -> None:
        self._replace(replace(self.get(flow.id), account_id=flow.account_id, configuration=flow.configuration))
        self._store.save_version(flow)

    def capital_changes(self, flow_ids: Iterable[FlowId], window: TimeWindow, limit: int) -> tuple[CapitalChange, ...]:
        # As the identity of the rows of the database: of two changes of a flow at one instant, the later saved first.
        saved = self._changes_within(flow_ids, window)
        return tuple(sorted(reversed(saved), key=lambda change: change.changed_at, reverse=True)[:limit])

    def count_capital_changes(self, flow_ids: Iterable[FlowId], window: TimeWindow) -> int:
        return len(self._changes_within(flow_ids, window))

    def _changes_within(self, flow_ids: Iterable[FlowId], window: TimeWindow) -> tuple[CapitalChange, ...]:
        own = {flow.id for flow in self.list()} & set(flow_ids)
        return tuple(
            change
            for flow_id, changes in self._store.capital_changes.items()
            if flow_id in own
            for change in changes
            if window.contains(change.changed_at)
        )

    def _replace(self, flow: Flow) -> None:
        self._store.flows = [flow if each.id == flow.id else each for each in self._store.flows]


class InMemoryAutomaticPauseAdapter:
    """Bound to one tenant: pauses only its active flows, keeping the reason beside them."""

    def __init__(self, store: FlowStore, tenant_id: TenantId) -> None:
        self._store = store
        self._tenant_id = tenant_id

    def pause(self, flow_ids: Sequence[FlowId], reason: str) -> None:
        for index, flow in enumerate(self._store.flows):
            if flow.tenant_id == self._tenant_id and flow.id in flow_ids and flow.status is FlowStatus.ACTIVE:
                self._store.flows[index] = replace(flow, status=FlowStatus.PAUSED)
                self._store.pause_reasons[flow.id] = reason


class InMemoryFlowTimingAdapter:
    """Bound to one tenant: the anchor, the pause reason and the first start the store keeps beside its flows."""

    def __init__(self, store: FlowStore, tenant_id: TenantId) -> None:
        self._store = store
        self._tenant_id = tenant_id

    def timings(self) -> dict[FlowId, FlowTiming]:
        return {
            flow.id: FlowTiming(
                self._store.anchors.get(flow.id),
                self._store.pause_reasons.get(flow.id),
                self._store.first_starts.get(flow.id),
            )
            for flow in self._store.of(self._tenant_id)
        }

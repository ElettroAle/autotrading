"""Fake of the updates of the automatic universes of the flows, in the database of the flows of every tenant."""

from dataclasses import replace

from autotrading.application.tenancy.errors import CrossTenantAccessError
from autotrading.domain.flows.asset_universe import UniverseUpdate
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.flow_repository import FlowStore


class InMemoryFlowUniverseRepositoryAdapter:
    """Bound to one tenant; as the real adapter, the flow in force takes the assets of its latest update (R7.2.4)."""

    def __init__(self, store: FlowStore, tenant_id: TenantId) -> None:
        self._store = store
        self._tenant_id = tenant_id

    def latest(self, flow_id: FlowId) -> UniverseUpdate | None:
        if not any(flow.id == flow_id for flow in self._store.of(self._tenant_id)):
            return None
        updates = self._store.universes.get(flow_id, [])
        return updates[-1] if updates else None

    def add(self, flow: Flow, update: UniverseUpdate) -> None:
        if flow.tenant_id != self._tenant_id:
            raise CrossTenantAccessError
        self._store.universes.setdefault(flow.id, []).append(update)
        flows = self._store.flows
        index = next(index for index, each in enumerate(flows) if each.id == flow.id)
        current = flows[index]
        flows[index] = replace(current, configuration=replace(current.configuration, assets=update.assets))

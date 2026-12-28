from collections.abc import Iterable
from uuid import UUID

from autotrading.domain.flows.errors import AssetsAssignedToOtherFlowError
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_id import FlowId


def require_assets_free(
    account_id: UUID, assets: tuple[str, ...], flows: Iterable[Flow], excluding: FlowId | None = None
) -> None:
    """No other flow of the account, archived ones and drafts aside, already trades one of the assets (R1.1.2)."""
    for flow in _others_on(account_id, flows, excluding):
        shared = tuple(asset for asset in assets if asset in flow.configuration.assets)
        if shared:
            raise AssetsAssignedToOtherFlowError(flow.name.value, shared)


def assets_taken(account_id: UUID, flows: Iterable[Flow], excluding: FlowId | None = None) -> frozenset[str]:
    """The assets the other flows of the account trade, archived ones and drafts aside: an automatic universe leaves
    them out (R1.1.2, R7.2.4)."""
    return frozenset(asset for flow in _others_on(account_id, flows, excluding) for asset in flow.configuration.assets)


def _others_on(account_id: UUID, flows: Iterable[Flow], excluding: FlowId | None) -> Iterable[Flow]:
    return (
        flow for flow in flows if flow.account_id == account_id and flow.status.holds_account and flow.id != excluding
    )

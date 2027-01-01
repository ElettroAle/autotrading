from uuid import UUID

from autotrading.application.flows.ports import FlowLedgerPort, FlowRepositoryPort
from autotrading.application.flows.quota_book import recorded_quota_book
from autotrading.application.flows.record_account_executions import RecordAccountExecutionsUseCase
from autotrading.domain.flows.asset_quota import AssetShare
from autotrading.domain.flows.flow_id import FlowId


class ReadAssetShareUseCase:
    """The share of a flow on an asset of its account, as an order of the flow is about to be sent: none for an asset
    the flow has alone.

    What the exchange executed so far is recorded first, so the quotas of a shared asset are born from the position
    open before the order of another flow reaches it, and the quota of the flow holds its last executions (R1.1.10,
    ADR aperture-e-chiusure-di-un-flusso-sulla-sua-quota).
    """

    def __init__(
        self, flows: FlowRepositoryPort, recording: RecordAccountExecutionsUseCase, ledger: FlowLedgerPort
    ) -> None:
        self._flows = flows
        self._recording = recording
        self._ledger = ledger

    def execute(self, account_id: UUID, flow_id: UUID, asset: str) -> AssetShare | None:
        flows = tuple(flow for flow in self._flows.list() if flow.belongs_to(account_id))
        book = recorded_quota_book(flows, self._recording, self._ledger, (account_id, asset))
        return None if book is None else book.share_of(FlowId(flow_id), asset, flows)

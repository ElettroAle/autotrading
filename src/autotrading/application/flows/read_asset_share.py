from uuid import UUID

from autotrading.application.flows.ports import FlowLedgerPort, FlowRepositoryPort
from autotrading.application.flows.record_account_executions import (
    RecordAccountExecutionsCommand,
    RecordAccountExecutionsUseCase,
)
from autotrading.domain.flows.asset_quota import AssetShare, QuotaBook
from autotrading.domain.flows.flow import Flow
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
        if asset not in self._book_of(account_id, flows).shared:
            return None
        self._recording.execute(RecordAccountExecutionsCommand(account_id))
        book = self._book_of(account_id, flows)
        if asset not in book.shared:
            return None
        return book.share_of(FlowId(flow_id), asset, flows)

    def _book_of(self, account_id: UUID, flows: tuple[Flow, ...]) -> QuotaBook:
        return QuotaBook.of(account_id, flows, self._ledger.quotas_of(account_id))

from uuid import UUID

from autotrading.application.flows.ports import FlowLedgerPort, FlowRepositoryPort
from autotrading.application.flows.quota_book import recorded_quota_book
from autotrading.application.flows.record_account_executions import RecordAccountExecutionsUseCase
from autotrading.domain.flows.asset_quota import HeldQuota


class ReadAssetQuotasUseCase:
    """The quotas of the flows on an asset of an account, with what the exchange executed so far: none for an asset
    not shared. The protections of the quotas are set from them (R1.1.10, ADR
    stop-delle-quote-sull-exchange-e-sorvegliati).
    """

    def __init__(
        self, flows: FlowRepositoryPort, recording: RecordAccountExecutionsUseCase, ledger: FlowLedgerPort
    ) -> None:
        self._flows = flows
        self._recording = recording
        self._ledger = ledger

    def execute(self, account_id: UUID, asset: str) -> tuple[HeldQuota, ...] | None:
        flows = tuple(flow for flow in self._flows.list() if flow.belongs_to(account_id))
        book = recorded_quota_book(flows, self._recording, self._ledger, (account_id, asset))
        return None if book is None else book.held_on(asset)

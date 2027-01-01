from autotrading.application.flows.ports import FlowLedgerPort, FlowRepositoryPort
from autotrading.domain.flows.asset_quota import SharedAsset


class ListSharedAssetsUseCase:
    """The assets of the accounts of the tenant the flows hold quotas of, for the check that watches their stops
    (R1.1.10, ADR stop-delle-quote-sull-exchange-e-sorvegliati).
    """

    def __init__(self, flows: FlowRepositoryPort, ledger: FlowLedgerPort) -> None:
        self._flows = flows
        self._ledger = ledger

    def execute(self) -> tuple[SharedAsset, ...]:
        accounts = dict.fromkeys(
            flow.account_id
            for flow in self._flows.list()
            if flow.account_id is not None and flow.belongs_to(flow.account_id)
        )
        return tuple(
            SharedAsset(account_id, asset)
            for account_id in accounts
            for asset in sorted({quota.asset for quota in self._ledger.quotas_of(account_id)})
        )

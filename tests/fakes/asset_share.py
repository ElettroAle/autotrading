"""Fake of the shares of the flows on the assets they share: those a test gave, no shared asset otherwise."""

from uuid import UUID

from autotrading.domain.flows.asset_quota import AssetShare


class FakeAssetShareAdapter:
    def __init__(self) -> None:
        self.shares: dict[tuple[UUID, UUID, str], AssetShare] = {}

    def execute(self, account_id: UUID, flow_id: UUID, asset: str) -> AssetShare | None:
        return self.shares.get((account_id, flow_id, asset))

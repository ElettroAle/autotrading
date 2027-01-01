"""Fake of the quotas of the flows on the shared assets: those a test gave, no shared asset otherwise."""

from uuid import UUID

from autotrading.domain.flows.asset_quota import HeldQuota


class FakeAssetQuotasAdapter:
    def __init__(self) -> None:
        self.quotas: dict[tuple[UUID, str], tuple[HeldQuota, ...]] = {}

    def execute(self, account_id: UUID, asset: str) -> tuple[HeldQuota, ...] | None:
        return self.quotas.get((account_id, asset))

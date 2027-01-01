"""The assets the flows share as the order use cases receive them, composed on fakes."""

from collections.abc import Mapping

from autotrading.application.orders.align_quota_protections import AlignQuotaProtectionsUseCase
from autotrading.application.orders.ports import ExchangeConnection, ProtectionRepositoryPort
from autotrading.application.orders.shared_assets import SharedAssets
from tests.fakes.asset_orders_exclusion import InMemoryAssetOrdersExclusionAdapter
from tests.fakes.asset_quotas import FakeAssetQuotasAdapter
from tests.fakes.asset_share import FakeAssetShareAdapter
from tests.fakes.offset_quotas_closing import FakeOffsetQuotasClosingAdapter


def no_shared_assets() -> SharedAssets:
    return SharedAssets(
        FakeAssetShareAdapter(),
        InMemoryAssetOrdersExclusionAdapter(),
        FakeAssetQuotasAdapter(),
        FakeOffsetQuotasClosingAdapter(),
    )


def alignment(
    exchanges: Mapping[str, ExchangeConnection],
    protections: ProtectionRepositoryPort,
    shared: SharedAssets | None = None,
) -> AlignQuotaProtectionsUseCase:
    """Who sets the protections of the quotas, composed as the worker does, on no shared asset unless one is given."""
    return AlignQuotaProtectionsUseCase(exchanges, protections, shared or no_shared_assets())

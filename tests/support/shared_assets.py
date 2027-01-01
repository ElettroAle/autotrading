"""The assets the flows share as the order use cases receive them, composed on fakes."""

from autotrading.application.orders.shared_assets import SharedAssets
from tests.fakes.asset_orders_exclusion import InMemoryAssetOrdersExclusionAdapter
from tests.fakes.asset_share import FakeAssetShareAdapter


def no_shared_assets() -> SharedAssets:
    return SharedAssets(FakeAssetShareAdapter(), InMemoryAssetOrdersExclusionAdapter())

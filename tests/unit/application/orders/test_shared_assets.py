"""What the orders of a flow meet on an asset other flows of its account have (R1.1.10, ADR
aperture-e-chiusure-di-un-flusso-sulla-sua-quota)."""

from decimal import Decimal
from uuid import uuid4

import pytest

from autotrading.application.orders.shared_assets import SharedAssets
from autotrading.domain.flows.asset_quota import AssetShare
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.held_position import HeldPosition
from tests.fakes.asset_orders_exclusion import InMemoryAssetOrdersExclusionAdapter
from tests.fakes.asset_quotas import FakeAssetQuotasAdapter
from tests.fakes.asset_share import FakeAssetShareAdapter
from tests.fakes.offset_quotas_closing import FakeOffsetQuotasClosingAdapter
from tests.fakes.order_exchange import FakeOrderExchangeAdapter
from tests.support.trading import new_access

ACCOUNT, FLOW = uuid4(), uuid4()
ON_EXCHANGE = HeldPosition("ETH", Direction.LONG, Decimal(3), 4, Decimal(100))


class Bench:
    def __init__(self) -> None:
        self.shares = FakeAssetShareAdapter()
        self.exclusion = InMemoryAssetOrdersExclusionAdapter()
        self.shared = SharedAssets(
            self.shares, self.exclusion, FakeAssetQuotasAdapter(), FakeOffsetQuotasClosingAdapter()
        )
        self.exchange = FakeOrderExchangeAdapter()
        self.access = new_access()
        self.exchange.hold(self.access, ON_EXCHANGE)

    def shares_eth(self, size: str, lowest: int = 2) -> None:
        self.shares.shares[ACCOUNT, FLOW, "ETH"] = AssetShare(Decimal(size), Decimal(90), 3, lowest)

    def position(self, flow_id: object = FLOW) -> HeldPosition | None:
        holder = (ACCOUNT, None if flow_id is None else FLOW)
        return self.shared.position(self.exchange, self.access, holder, "ETH")


@pytest.fixture
def bench() -> Bench:
    return Bench()


def test_the_position_of_an_asset_a_flow_has_alone_is_the_one_of_the_exchange(bench: Bench) -> None:
    assert bench.position() == ON_EXCHANGE


def test_without_a_flow_the_position_is_the_one_of_the_account(bench: Bench) -> None:
    bench.shares_eth("1")

    assert bench.position(None) == ON_EXCHANGE


@pytest.mark.parametrize(("size", "direction"), [("2", Direction.LONG), ("-2", Direction.SHORT)])
def test_on_a_shared_asset_the_position_of_a_flow_is_its_quota(bench: Bench, size: str, direction: Direction) -> None:
    bench.shares_eth(size)

    assert bench.position() == HeldPosition("ETH", direction, Decimal(2), 3, Decimal(90), quota=True)


def test_a_flow_without_a_quota_has_no_position_whatever_the_account_holds(bench: Bench) -> None:
    bench.shares_eth("0")

    assert bench.position() is None


@pytest.mark.parametrize(("wanted", "sent"), [(5, 2), (1, 1)])
def test_an_opening_on_a_shared_asset_takes_the_lowest_leverage(bench: Bench, wanted: int, sent: int) -> None:
    bench.shares_eth("0", lowest=2)

    assert bench.shared.leverage(ACCOUNT, FLOW, "ETH", wanted) == sent


def test_an_opening_on_an_asset_a_flow_has_alone_keeps_its_leverage(bench: Bench) -> None:
    assert bench.shared.leverage(ACCOUNT, FLOW, "ETH", 5) == 5


def test_the_orders_of_an_asset_are_held_and_released(bench: Bench) -> None:
    with bench.shared.held(ACCOUNT, "ETH"):
        assert bench.exclusion.holding == [(ACCOUNT, "ETH")]

    assert bench.exclusion.holding == []

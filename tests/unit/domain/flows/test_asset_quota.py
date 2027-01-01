from dataclasses import replace
from decimal import Decimal
from uuid import uuid4

import pytest

from autotrading.domain.flows.account_activity import AccountActivity
from autotrading.domain.flows.asset_quota import AssetQuota, AssetShare, QuotaBook
from autotrading.domain.flows.errors import QuotaPriceUnknownError
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.support.activity import a_position, an_activity
from tests.support.flows import a_configuration, a_flow

TENANT = TenantId(uuid4())
ACCOUNT = uuid4()
ALFA, BETA, GAMMA = FlowId.new(), FlowId.new(), FlowId.new()


def flow_on(*assets: str, status: FlowStatus = FlowStatus.ACTIVE) -> Flow:
    return a_flow(TENANT, account_id=ACCOUNT, status=status, configuration=a_configuration(assets=assets))


def quota(flow_id: FlowId, size: str, entry: str = "100", asset: str = "SOL", leverage: int = 2) -> AssetQuota:
    return AssetQuota(flow_id, asset, Decimal(size), Decimal(entry), leverage)


def book(*quotas: AssetQuota) -> QuotaBook:
    return QuotaBook(frozenset({"SOL"}), quotas)


def test_an_asset_is_shared_when_two_flows_holding_the_account_have_it() -> None:
    flows = [
        flow_on("SOL", "BTC"),
        flow_on("SOL", "ETH"),
        flow_on("BTC", status=FlowStatus.DRAFT),
        flow_on("ETH", status=FlowStatus.ARCHIVED),
        a_flow(TENANT, account_id=uuid4(), configuration=a_configuration(assets=("BTC",))),
    ]

    assert QuotaBook.of(ACCOUNT, flows, ()).shared == {"SOL"}


def test_the_quotas_of_an_asset_no_longer_shared_are_gone() -> None:
    flows = [flow_on("SOL"), flow_on("SOL")]
    recorded = (quota(ALFA, "1"), quota(ALFA, "1", asset="BTC"))

    assert QuotaBook.of(ACCOUNT, flows, recorded).quotas == (recorded[0],)


def test_the_open_position_of_an_asset_that_becomes_shared_is_the_quota_of_the_flow_that_had_it() -> None:
    position = a_position("SOL", size=Decimal(10), entry_price=Decimal(90), mark_price=Decimal(95), leverage=3)
    held = {ALFA: {"SOL": Decimal(10)}, BETA: {"SOL": Decimal(0), "BTC": Decimal(1)}}

    born = book().born(held, (position, a_position("BTC")))

    assert born.quotas == (AssetQuota(ALFA, "SOL", Decimal(10), Decimal(90), 3),)


def test_an_asset_with_quotas_gives_birth_to_no_other() -> None:
    existing = book(quota(ALFA, "1"))

    assert existing.born({BETA: {"SOL": Decimal(5)}}, (a_position("SOL"),)) == existing


@pytest.mark.parametrize(
    ("size", "price", "expected", "entry", "realized"),
    [
        ("5", "130", "15", "110", "0"),
        ("-4", "120", "6", "100", "80"),
        ("-10", "120", None, None, "200"),
        ("-16", "90", "-6", "90", "-100"),
    ],
)
def test_an_execution_moves_the_quota_and_realizes_on_its_own_entry(
    size: str, price: str, expected: str | None, entry: str | None, realized: str
) -> None:
    moved, pnl = book(quota(ALFA, "10")).filled(ALFA, "SOL", Decimal(size), Decimal(price), 2)

    assert pnl == Decimal(realized)
    assert [(q.size, q.entry_price) for q in moved.quotas] == (
        [] if expected is None else [(Decimal(expected), Decimal(entry or "0"))]
    )


def test_a_short_quota_gains_when_the_price_falls() -> None:
    moved, pnl = book(quota(ALFA, "-4", "110")).filled(ALFA, "SOL", Decimal(4), Decimal(100))

    assert (moved.quotas, pnl) == ((), Decimal(40))


def test_a_flow_without_a_quota_starts_one() -> None:
    moved, pnl = book(quota(ALFA, "10")).filled(BETA, "SOL", Decimal(-4), Decimal(110))

    assert pnl == 0
    assert [(q.flow_id, q.size, q.leverage) for q in moved.quotas] == [(ALFA, Decimal(10), 2), (BETA, Decimal(-4), 1)]


def test_the_shares_of_an_amount_follow_the_signed_quotas_and_add_up_to_it() -> None:
    three = book(quota(ALFA, "1"), quota(BETA, "1"), quota(GAMMA, "1"))

    shares = three.shares("SOL", Decimal(-1))

    assert [flow_id for flow_id, _ in shares] == [ALFA, BETA, GAMMA]
    assert sum(amount for _, amount in shares) == Decimal(-1)


def test_quotas_that_cancel_each_other_out_give_nothing_to_divide_on() -> None:
    assert book(quota(ALFA, "10"), quota(BETA, "-10")).shares("SOL", Decimal(1)) == ()


def activity_with_sol() -> AccountActivity:
    positions = (a_position("SOL", size=Decimal(6), mark_price=Decimal(120)), a_position("BTC"))
    return an_activity(positions=positions)


def test_a_flow_sees_its_quota_on_a_shared_asset_and_the_exchange_on_the_others() -> None:
    flow = flow_on("SOL", "BTC")
    own = book(quota(flow.id, "-4", "110"), quota(ALFA, "10"))

    seen = own.activity_of(flow, activity_with_sol()).positions

    assert [(p.asset, p.side, p.size) for p in seen] == [
        ("BTC", TradeSide.LONG, Decimal(1)),
        ("SOL", TradeSide.SHORT, Decimal(4)),
    ]
    assert (seen[1].unrealized_pnl, seen[1].margin, seen[1].mark_price) == (Decimal(-40), Decimal(240), Decimal(120))


def test_a_quota_of_an_asset_with_no_net_position_is_valued_at_the_market_price() -> None:
    flow = flow_on("SOL")

    priced = book(quota(flow.id, "10")).priced((), {"SOL": Decimal(120)})

    (seen,) = priced.positions_of(flow, ())

    assert (seen.mark_price, seen.unrealized_pnl) == (Decimal(120), Decimal(200))


def test_a_quota_without_a_market_price_is_not_valued_at_a_past_price() -> None:
    flow = flow_on("SOL")

    with pytest.raises(QuotaPriceUnknownError):
        book(quota(flow.id, "10")).positions_of(flow, ())


def test_a_flow_that_does_not_hold_its_account_has_no_quota() -> None:
    flow = flow_on("SOL", status=FlowStatus.ARCHIVED)

    assert book(quota(flow.id, "10")).positions_of(flow, activity_with_sol().positions) == ()


def test_a_short_quota_takes_the_opposite_of_what_the_net_long_position_pays() -> None:
    shares = book(quota(BETA, "-4"), quota(ALFA, "10")).shares("SOL", Decimal("-0.6"))

    assert shares == ((BETA, Decimal("0.4")), (ALFA, Decimal("-1.0")))


def test_a_quota_of_a_flow_whose_asset_left_its_universe_keeps_the_asset_shared() -> None:
    staying, left = flow_on("SOL"), flow_on("BTC")

    assert QuotaBook.of(ACCOUNT, [staying, left], (quota(left.id, "1"),)).shared == {"SOL"}


def test_the_quota_of_a_flow_that_holds_the_account_no_more_counts_for_nothing() -> None:
    staying, archived = flow_on("SOL"), flow_on("SOL", status=FlowStatus.ARCHIVED)

    assert QuotaBook.of(ACCOUNT, [staying, archived], (quota(archived.id, "1"),)).shared == frozenset()


def leveraged(maximum: int, *assets: str, status: FlowStatus = FlowStatus.ACTIVE) -> Flow:
    limits = replace(a_configuration().risk_limits, max_leverage=maximum)
    configuration = replace(a_configuration(assets=assets), risk_limits=limits)
    return a_flow(TENANT, account_id=ACCOUNT, status=status, configuration=configuration)


def test_the_share_of_a_flow_is_its_quota_with_the_lowest_leverage_of_the_flows_of_the_asset() -> None:
    flows = [
        leveraged(5, "SOL"),
        leveraged(3, "SOL"),
        leveraged(1, "BTC"),
        leveraged(1, "SOL", status=FlowStatus.DRAFT),
    ]

    share = book(quota(ALFA, "-4", entry="90", leverage=4)).share_of(ALFA, "SOL", flows)

    assert share == AssetShare(Decimal(-4), Decimal(90), 4, 3)


def test_the_leverage_of_an_open_quota_limits_the_asset_too() -> None:
    share = book(quota(ALFA, "1", leverage=2)).share_of(BETA, "SOL", [leveraged(5, "SOL")])

    assert share == AssetShare(Decimal(0), Decimal(0), 2, 2)


def test_the_shared_assets_whose_position_is_not_the_sum_of_the_quotas_come_with_the_difference() -> None:
    quotas = QuotaBook(frozenset({"SOL", "ETH"}), (quota(ALFA, "10"), quota(BETA, "-4")))

    assert quotas.net_of("SOL") == Decimal(6)
    assert quotas.unmatched((a_position("SOL", size=Decimal(9)),)) == {"SOL": Decimal(3)}
    assert quotas.unmatched((a_position("SOL", size=Decimal(6)), a_position("ETH"))) == {"ETH": Decimal(1)}
    assert quotas.unmatched(()) == {"SOL": Decimal(-6)}


def test_an_execution_on_the_account_takes_from_every_quota_in_proportion() -> None:
    assert book(quota(ALFA, "10"), quota(BETA, "-4")).closing_parts("SOL", Decimal(-3)) == (
        (ALFA, Decimal(-5)),
        (BETA, Decimal(2)),
    )


def test_quotas_that_cancel_each_other_out_close_a_fraction_of_each() -> None:
    assert book(quota(ALFA, "10"), quota(BETA, "-10")).offsetting_parts("SOL", Decimal("0.4")) == (
        (ALFA, Decimal(-4)),
        (BETA, Decimal(4)),
    )


@pytest.mark.parametrize(
    ("of_direction", "expected"),
    [(False, {ALFA: Decimal(6), BETA: Decimal(3), GAMMA: Decimal(3)}), (True, {ALFA: Decimal(8), BETA: Decimal(4)})],
)
def test_a_cost_goes_to_every_quota_or_only_to_those_in_the_direction_of_the_position(
    of_direction: bool, expected: dict[FlowId, Decimal]
) -> None:
    quotas = book(quota(ALFA, "10"), quota(BETA, "5"), quota(GAMMA, "-5"))

    assert quotas.costs("SOL", Decimal(12), of_direction=of_direction) == expected


def test_the_price_of_a_position_of_the_account_wins_over_the_one_read_apart() -> None:
    priced = book(quota(ALFA, "1")).priced(
        (a_position("SOL", mark_price=Decimal(130)),), {"SOL": Decimal(90), "ETH": Decimal(2000)}
    )

    assert priced.marks == {"SOL": Decimal(130), "ETH": Decimal(2000)}

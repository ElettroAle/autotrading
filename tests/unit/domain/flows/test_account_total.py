"""The flows of an account seen together (R2.2.9, ADR
vista-complessiva-del-conto-come-lettura-dalle-letture-registrate)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from autotrading.domain.flows.account_activity import AccountPosition
from autotrading.domain.flows.account_total import AccountTotal, FlowShare
from autotrading.domain.flows.capital_change import CapitalChange, CapitalChangeReason
from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.exit_plan import ExitPlan
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.flow_state import FlowState
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.tenancy.user_id import UserId

NOW = datetime(2026, 12, 20, 12, tzinfo=UTC)
ZERO = Decimal(0)


def a_state(
    *,
    capital: int = 1000,
    pnl: int = 0,
    positions: tuple[AccountPosition, ...] = (),
    exit_plans: dict[str, ExitPlan] | None = None,
) -> FlowState:
    return FlowState(
        FlowId.new(),
        "USDC",
        Decimal(capital),
        positions,
        Decimal(pnl),
        ZERO,
        ZERO,
        exit_plans=frozendict(exit_plans or {}),
    )


def a_position(asset: str, side: TradeSide, size: int, pnl: int = 0) -> AccountPosition:
    return AccountPosition(asset, side, Decimal(size), ZERO, Decimal(pnl), 2, Decimal(100), Decimal(100))


def a_curve(state: FlowState, *values: tuple[int, int]) -> tuple[EquitySnapshot, ...]:
    """Snapshots of the state at the hours before now with the equity given."""
    return tuple(
        EquitySnapshot(
            state.flow_id.value,
            NOW - timedelta(hours=hours),
            state.allocated_capital,
            Decimal(equity) - state.allocated_capital,
            ZERO,
            ZERO,
            ZERO,
        )
        for hours, equity in values
    )


def the_flow(name: str, state: FlowState, curve: tuple[EquitySnapshot, ...] = ()) -> FlowShare:
    return FlowShare(name, state, curve)


def total_of(*shares: FlowShare) -> AccountTotal:
    return AccountTotal.of("USDC", shares, NOW)


def test_the_total_sums_values_and_gains_of_the_period() -> None:
    alfa, beta = a_state(pnl=120), a_state(pnl=-40)

    total = total_of(
        the_flow("beta", beta, a_curve(beta, (2, 1000), (0, 960))),
        the_flow("alfa", alfa, a_curve(alfa, (2, 1000), (0, 1120))),
    )

    assert (total.value, total.gain, total.gain_percent) == (Decimal(2080), Decimal(80), Decimal("4.00"))
    assert [(each.flow_name, each.value, each.gain) for each in total.flows] == [
        ("alfa", Decimal(1120), Decimal(120)),
        ("beta", Decimal(960), Decimal(-40)),
    ]
    assert [each.weight_percent for each in total.flows] == [Decimal("53.85"), Decimal("46.15")]
    assert total.flows[0].flow_id == alfa.flow_id.value


def test_the_gain_leaves_out_the_money_a_change_of_capital_moved() -> None:
    state = a_state(capital=1500, pnl=10)
    change = CapitalChange(
        state.flow_id,
        NOW - timedelta(hours=1),
        Decimal(1000),
        Decimal(1500),
        UserId("anna"),
        CapitalChangeReason.INCREASE,
        Decimal(500),
        value_before=Decimal(1010),
    )
    state = FlowState(state.flow_id, "USDC", Decimal(1500), (), Decimal(10), ZERO, ZERO, capital_changes=(change,))
    curve = (
        *a_curve(a_state(capital=1000), (2, 1000)),
        *a_curve(state, (0, 1510)),
    )

    total = total_of(the_flow("alfa", state, curve))

    assert total.gain == Decimal(10)


def test_the_line_sums_the_last_value_known_of_every_flow_at_every_instant() -> None:
    alfa, beta = a_state(pnl=20), a_state(capital=500, pnl=5)

    total = total_of(
        the_flow("alfa", alfa, a_curve(alfa, (3, 1000), (1, 1020))),
        the_flow("beta", beta, a_curve(beta, (2, 500), (0, 505))),
    )

    # Before its first value of the period a flow counts at it: a flow that begins later moves no line.
    assert [(point.instant, point.value) for point in total.points] == [
        (NOW - timedelta(hours=3), Decimal(1500)),
        (NOW - timedelta(hours=2), Decimal(1500)),
        (NOW - timedelta(hours=1), Decimal(1520)),
        (NOW, Decimal(1525)),
    ]
    assert [point.value for point in total.flows[1].points] == [Decimal(500), Decimal(505)]


def test_a_flow_without_values_in_the_period_counts_at_its_value_now() -> None:
    alfa, beta = a_state(), a_state(capital=500)

    total = total_of(the_flow("alfa", alfa, a_curve(alfa, (1, 990), (0, 1000))), the_flow("beta", beta))

    assert [point.value for point in total.points] == [Decimal(1490), Decimal(1500)]
    assert total.flows[1].points == ()
    assert total.flows[1].gain == ZERO


def test_a_past_period_counts_no_value_read_now() -> None:
    alfa, beta = a_state(), a_state(capital=500)

    total = total_of(the_flow("alfa", alfa, a_curve(alfa, (5, 990))), the_flow("beta", beta))

    assert [(point.instant, point.value) for point in total.points] == [(NOW - timedelta(hours=5), Decimal(990))]


def test_without_any_value_in_the_period_there_is_no_line() -> None:
    total = total_of(the_flow("alfa", a_state()), the_flow("beta", a_state()))

    assert (total.points, total.value, total.gain) == ((), Decimal(2000), ZERO)


def test_percents_are_absent_without_money_to_measure_them_on() -> None:
    total = total_of(the_flow("alfa", a_state(capital=0)))

    assert (total.gain_percent, total.flows[0].weight_percent) == (None, None)


def test_positions_are_grouped_by_asset_with_both_exposures_and_their_sum() -> None:
    alfa = a_state(
        positions=(a_position("SOL", TradeSide.LONG, 10, 7), a_position("BTC", TradeSide.LONG, 1)),
        exit_plans={"SOL": ExitPlan(stop=Decimal(90))},
    )
    beta = a_state(positions=(a_position("SOL", TradeSide.SHORT, 4, -2),))

    total = total_of(the_flow("beta", beta), the_flow("alfa", alfa))

    btc, sol = total.assets
    assert (sol.asset, sol.side, sol.size) == ("SOL", TradeSide.LONG, Decimal(6))
    assert (sol.long_size, sol.short_size, sol.unrealized_pnl) == (Decimal(10), Decimal(4), Decimal(5))
    assert [
        (each.flow_name, each.side, each.size, each.entry_price, each.stop_price, each.unrealized_pnl)
        for each in sol.quotas
    ] == [
        ("alfa", TradeSide.LONG, Decimal(10), Decimal(100), Decimal(90), Decimal(7)),
        ("beta", TradeSide.SHORT, Decimal(4), Decimal(100), None, Decimal(-2)),
    ]
    assert (btc.asset, btc.size, [each.flow_name for each in btc.quotas]) == ("BTC", Decimal(1), ["alfa"])


def test_quotas_that_cancel_each_other_out_have_no_side_and_a_short_net_is_short() -> None:
    alfa = a_state(positions=(a_position("SOL", TradeSide.LONG, 2), a_position("ETH", TradeSide.SHORT, 3)))
    beta = a_state(positions=(a_position("SOL", TradeSide.SHORT, 2), a_position("ETH", TradeSide.LONG, 1)))

    eth, sol = total_of(the_flow("alfa", alfa), the_flow("beta", beta)).assets

    assert (sol.side, sol.size) == (None, ZERO)
    assert (eth.side, eth.size) == (TradeSide.SHORT, Decimal(2))

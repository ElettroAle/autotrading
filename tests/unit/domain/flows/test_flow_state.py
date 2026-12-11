from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from autotrading.domain.flows.account_activity import AccountPosition
from autotrading.domain.flows.capital_change import CapitalChange, CapitalChangeReason
from autotrading.domain.flows.exit_plan import ExitPlan
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_state import FlowState, PositionMismatch
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.ledger import FlowTotals
from autotrading.domain.flows.reopening_block import ReopeningBlock
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.flows.waiting_order import FlowWaitingOrder
from autotrading.domain.tenancy.tenant_id import TenantId
from autotrading.domain.tenancy.user_id import UserId
from tests.support.activity import a_position, an_activity
from tests.support.flows import a_configuration, a_flow

TENANT = TenantId(uuid4())


def cashed_out(flow: Flow, *profits: Decimal) -> tuple[CapitalChange, ...]:
    capital = flow.configuration.assigned_capital
    return tuple(
        CapitalChange(
            flow.id,
            datetime(2026, 11, 16, 10, minute, tzinfo=UTC),
            capital,
            capital,
            UserId("anna"),
            CapitalChangeReason.CASH_OUT,
            profit,
            value_before=capital + profit,
            cashed_profit=profit,
        )
        for minute, profit in enumerate(profits)
    )


def flow_on(*assets: str, capital: Decimal = Decimal(500)) -> Flow:
    return a_flow(TENANT, configuration=a_configuration(assets=assets, allocated_capital=capital))


def totals_of(
    flow: Flow,
    *,
    realized_pnl: Decimal = Decimal(0),
    fees: Decimal = Decimal(0),
    funding: Decimal = Decimal(0),
) -> FlowTotals:
    return FlowTotals(flow.id, realized_pnl, fees, funding)


def test_the_flow_has_only_the_positions_on_its_assets() -> None:
    flow = flow_on("BTC", "SOL")
    activity = an_activity(positions=(a_position("BTC"), a_position("ETH"), a_position("SOL")))

    state = FlowState.attributed(flow, activity, totals_of(flow))

    assert [position.asset for position in state.positions] == ["BTC", "SOL"]


def test_realized_pnl_fees_and_funding_come_from_the_running_totals_of_the_ledger() -> None:
    flow = flow_on("BTC")

    state = FlowState.attributed(
        flow, an_activity(), totals_of(flow, realized_pnl=Decimal(40), fees=Decimal(2), funding=Decimal(-3))
    )

    assert (state.realized_pnl, state.fees, state.funding) == (Decimal(40), Decimal(2), Decimal(-3))


def test_the_liquidity_is_the_capital_plus_the_realized_pnl_and_funding_less_fees_and_margin() -> None:
    flow = flow_on("BTC")
    activity = an_activity(positions=(a_position("BTC", margin=Decimal(100)),))

    state = FlowState.attributed(
        flow, activity, totals_of(flow, realized_pnl=Decimal(40), fees=Decimal(2), funding=Decimal(-5))
    )

    assert state.margin == Decimal(100)
    assert state.available_liquidity == Decimal(433)


def test_the_total_value_adds_margin_and_unrealized_pnl() -> None:
    flow = flow_on("BTC", "SOL")
    activity = an_activity(
        positions=(
            a_position("BTC", margin=Decimal(60), unrealized_pnl=Decimal(8)),
            a_position("SOL", margin=Decimal(40), unrealized_pnl=Decimal(4)),
        ),
    )

    state = FlowState.attributed(flow, activity, totals_of(flow, realized_pnl=Decimal(38)))

    assert state.unrealized_pnl == Decimal(12)
    assert state.available_liquidity == Decimal(438)
    assert state.total_value == Decimal(550)


def test_a_flow_without_operations_keeps_its_capital_in_the_currency_of_the_account() -> None:
    flow = flow_on("BTC", capital=Decimal(1000))

    state = FlowState.attributed(flow, an_activity(), FlowTotals(flow.id))

    assert (state.flow_id, state.currency, state.allocated_capital) == (flow.id, "USDC", Decimal(1000))
    assert state.available_liquidity == state.total_value == Decimal(1000)


def expecting(flow: Flow, **positions: Decimal) -> FlowTotals:
    return FlowTotals(flow.id, positions=frozendict(positions))


def test_the_positions_the_flow_expects_match_those_on_the_account() -> None:
    flow = flow_on("BTC", "SOL")
    activity = an_activity(positions=(a_position("BTC", size=Decimal(2)), a_position("ETH", size=Decimal(9))))

    state = FlowState.attributed(flow, activity, expecting(flow, BTC=Decimal(2), SOL=Decimal(0)))

    assert state.position_mismatch() is None


def test_a_bigger_position_on_the_account_than_the_flow_expects_is_a_mismatch() -> None:
    flow = flow_on("BTC")
    activity = an_activity(positions=(a_position("BTC", size=Decimal("0.2")),))

    state = FlowState.attributed(flow, activity, expecting(flow, BTC=Decimal("0.1")))

    assert state.position_mismatch() == PositionMismatch("BTC", Decimal("0.1"), Decimal("0.2"))


def test_a_short_position_is_compared_with_its_sign() -> None:
    flow = flow_on("BTC")
    short = AccountPosition("BTC", TradeSide.SHORT, Decimal(1), Decimal(0), Decimal(0), 1, Decimal(100), Decimal(100))

    assert (
        FlowState.attributed(
            flow, an_activity(positions=(short,)), expecting(flow, BTC=Decimal(-1))
        ).position_mismatch()
        is None
    )
    assert FlowState.attributed(
        flow, an_activity(positions=(short,)), expecting(flow, BTC=Decimal(1))
    ).position_mismatch() == (PositionMismatch("BTC", Decimal(1), Decimal(-1)))


def test_a_position_the_flow_expects_and_the_account_no_longer_has_is_a_mismatch() -> None:
    flow = flow_on("BTC")

    state = FlowState.attributed(flow, an_activity(), expecting(flow, BTC=Decimal(1)))

    assert state.position_mismatch() == PositionMismatch("BTC", Decimal(1), Decimal(0))


def test_a_position_on_an_asset_of_the_flow_it_never_opened_is_a_mismatch() -> None:
    flow = flow_on("BTC")

    state = FlowState.attributed(flow, an_activity(positions=(a_position("BTC"),)), FlowTotals(flow.id))

    assert state.position_mismatch() == PositionMismatch("BTC", Decimal(0), Decimal(1))


def test_the_money_of_the_flow_is_the_capital_plus_realized_pnl_and_funding_less_fees_whatever_the_margin() -> None:
    flow = flow_on("BTC")
    activity = an_activity(positions=(a_position("BTC", margin=Decimal(100)),))

    state = FlowState.attributed(
        flow, activity, totals_of(flow, realized_pnl=Decimal(40), fees=Decimal(2), funding=Decimal(-5))
    )

    assert state.funds == Decimal(533)


def test_the_exit_plan_in_force_is_kept_only_for_the_positions_open() -> None:
    flow = flow_on("BTC", "SOL")
    activity = an_activity(positions=(a_position("BTC"),))
    plan = ExitPlan(Decimal(130), Decimal(90), "chiusura sotto 95")
    stale = ExitPlan(stop=Decimal(10))

    state = FlowState.attributed(flow, activity, totals_of(flow), exit_plans={"BTC": plan, "SOL": stale})

    assert state.exit_plans == {"BTC": plan}
    assert state.exit_plan_of("BTC") == plan


def test_a_position_without_a_plan_has_the_empty_one() -> None:
    flow = flow_on("BTC")

    state = FlowState.attributed(flow, an_activity(positions=(a_position("BTC"),)), totals_of(flow))

    assert state.exit_plan_of("BTC") == ExitPlan()


def test_the_profits_cashed_out_leave_the_money_and_the_value_of_the_flow() -> None:
    # ADR capitale-libero-al-netto-del-valore-dei-flussi: the money of the flow is net of what it cashed out.
    flow = flow_on("BTC")
    activity = an_activity(positions=(a_position("BTC", margin=Decimal(100), unrealized_pnl=Decimal(20)),))

    state = FlowState.attributed(
        flow, activity, totals_of(flow, realized_pnl=Decimal(118)), capital_changes=cashed_out(flow, Decimal(118))
    )

    assert (state.funds, state.available_liquidity, state.total_value) == (Decimal(500), Decimal(400), Decimal(520))


def test_the_pnl_of_the_flow_keeps_the_profits_cashed_out() -> None:
    flow = flow_on("BTC", capital=Decimal(400))
    activity = an_activity(positions=(a_position("BTC", unrealized_pnl=Decimal(-10)),))

    state = FlowState.attributed(
        flow, activity, totals_of(flow, realized_pnl=Decimal(118)), capital_changes=cashed_out(flow, Decimal(118))
    )

    assert state.pnl == Decimal(108)


def test_a_flow_never_cashed_out_has_its_whole_value() -> None:
    flow = flow_on("BTC")

    state = FlowState.attributed(flow, an_activity(), totals_of(flow, realized_pnl=Decimal(30)))

    assert (state.cashed_profit, state.total_value, state.pnl) == (Decimal(0), Decimal(530), Decimal(30))


def test_the_profits_cashed_out_are_the_sum_of_those_of_its_changes() -> None:
    flow = flow_on("BTC")
    changes = cashed_out(flow, Decimal(100), Decimal("18.5"))

    state = FlowState.attributed(
        flow, an_activity(), totals_of(flow, realized_pnl=Decimal("118.5")), capital_changes=changes
    )

    assert (state.capital_changes, state.cashed_profit) == (changes, Decimal("118.5"))


def test_the_state_holds_no_block_of_the_openings_unless_given() -> None:
    # R5.5.2, ADR controllo-delle-riaperture-dopo-perdite-consecutive.
    flow = flow_on("NEAR")
    state = FlowState.attributed(flow, an_activity(), totals_of(flow))
    block = ReopeningBlock(TradeSide.SHORT, "NEAR", 2, datetime(2026, 11, 26, 15, 30, tzinfo=UTC))

    assert state.reopening_blocks == ()
    assert state.blocking([block]).reopening_blocks == (block,)


def waiting_opening(filled: str = "0") -> FlowWaitingOrder:
    expires_at = datetime(2026, 12, 11, 14, 0, tzinfo=UTC)
    return FlowWaitingOrder(
        "BTC", TradeSide.LONG, True, Decimal(90000), Decimal("0.002"), Decimal(filled), 2, expires_at
    )


def test_the_margin_of_an_opening_still_waiting_is_taken_from_the_available_liquidity() -> None:
    flow = flow_on("BTC")
    state = FlowState.attributed(flow, an_activity(), totals_of(flow)).waiting((waiting_opening(),))

    assert state.waiting_orders == (waiting_opening(),)
    assert state.waiting_margin == Decimal(90)
    assert state.available_liquidity == Decimal(410)


def test_only_what_is_left_to_execute_of_a_waiting_opening_commits_margin() -> None:
    flow = flow_on("BTC")
    state = FlowState.attributed(flow, an_activity(), totals_of(flow)).waiting((waiting_opening("0.001"),))

    assert (state.waiting_margin, state.waiting_value) == (Decimal(45), Decimal(90))


def test_a_waiting_order_does_not_change_the_value_of_the_flow() -> None:
    flow = flow_on("BTC")
    state = FlowState.attributed(flow, an_activity(), totals_of(flow, realized_pnl=Decimal(40)))

    assert state.waiting((waiting_opening(),)).total_value == state.total_value == Decimal(540)


def test_a_flow_without_waiting_orders_commits_no_margin_beyond_its_positions() -> None:
    flow = flow_on("BTC")
    state = FlowState.attributed(flow, an_activity(), totals_of(flow))

    assert (state.waiting_orders, state.waiting_margin, state.available_liquidity) == ((), Decimal(0), Decimal(500))


def test_the_assets_with_an_opening_waiting_are_told_apart_from_the_closings() -> None:
    flow = flow_on("BTC", "ETH")
    closing = FlowWaitingOrder(
        "ETH", TradeSide.LONG, False, Decimal(4000), Decimal(1), Decimal(0), 2, datetime(2026, 12, 11, tzinfo=UTC)
    )
    state = FlowState.attributed(flow, an_activity(), totals_of(flow)).waiting((waiting_opening(), closing))

    assert state.waiting_openings == frozenset({"BTC"})


def test_the_assets_a_closing_waits_on_are_told_apart_from_those_of_the_openings() -> None:
    flow = flow_on("BTC")
    closing = replace(waiting_opening(), opening=False)
    state = FlowState.attributed(flow, an_activity(), totals_of(flow)).waiting((closing,))

    assert state.waiting_closings == frozenset({"BTC"})
    assert state.waiting_openings == frozenset()
    assert state.waiting_margin == Decimal(0)


def archived_on(*assets: str, capital: Decimal = Decimal(500)) -> Flow:
    return replace(flow_on(*assets, capital=capital), status=FlowStatus.ARCHIVED)


def test_an_archived_flow_is_attributed_no_position_of_the_flow_that_took_its_assets() -> None:
    """ADR conto-riletto-e-stato-dopo-lo-stop-e-l-archiviazione-del-flusso."""
    flow = archived_on("HYPE")
    taken = a_position("HYPE", margin=Decimal("479.55"), unrealized_pnl=Decimal("-20.36"))

    state = FlowState.attributed(flow, an_activity(positions=(taken,)), totals_of(flow, realized_pnl=Decimal(-40)))

    assert state.positions == ()
    assert (state.margin, state.unrealized_pnl) == (Decimal(0), Decimal(0))
    assert state.total_value == Decimal(460)


def test_the_state_of_a_flow_off_its_account_comes_from_the_totals_of_its_ledger_alone() -> None:
    """ADR conto-riletto-e-stato-dopo-lo-stop-e-l-archiviazione-del-flusso."""
    flow = archived_on("BTC")
    totals = FlowTotals(flow.id, Decimal("-69.57"), Decimal(2), Decimal(1), frozendict({"BTC": Decimal(0)}))
    changes = cashed_out(flow, Decimal(10))

    state = FlowState.off_account(flow, "USDC", totals, changes)

    assert (state.flow_id, state.currency, state.allocated_capital) == (flow.id, "USDC", Decimal(500))
    assert (state.positions, state.margin, state.unrealized_pnl) == ((), Decimal(0), Decimal(0))
    assert (state.realized_pnl, state.fees, state.funding) == (Decimal("-69.57"), Decimal(2), Decimal(1))
    assert state.expected_positions == {"BTC": Decimal(0)}
    assert state.capital_changes == changes
    assert state.total_value == state.available_liquidity == Decimal("419.43")


def test_the_state_of_a_flow_off_its_account_has_no_change_of_capital_unless_given() -> None:
    flow = archived_on("BTC")

    state = FlowState.off_account(flow, "USDC", FlowTotals(flow.id))

    assert state.capital_changes == ()
    assert state.total_value == Decimal(500)

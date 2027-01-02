"""The exchange of a trial translates the approved orders of a cycle to the virtual account on the past market (R4.2.3,
ADR la-prova-esegue-il-grafo-del-ciclo-con-porte-simulate).
"""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import cast
from uuid import uuid4

from autotrading.adapters.outbound.process_memory.composition import process_memory_trial_exchange_adapters
from autotrading.adapters.outbound.process_memory.trial_exchange import ProcessMemoryTrialExchangeAdapter
from autotrading.domain.flows.closed_position import CloseReason
from autotrading.domain.flows.cycle_flow import CycleFlow
from autotrading.domain.flows.cycle_order import CycleOrder
from autotrading.domain.flows.execution_mode import ExecutionMode
from autotrading.domain.flows.exit_plan import ExitPlan, ExitPlanChange
from autotrading.domain.flows.flow_configuration import FlowConfiguration
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.risk_outcome import ApprovedClose, ApprovedOpening, ApprovedOutcome, ApprovedUpdate
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.flows.trailing_stop import TrailingStop
from autotrading.domain.flows.trial_history import CandleSpan, TrialAssetHistory, TrialHistory
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.trial_market_history import RULES, FakeTrialMarketHistoryAdapter
from tests.support.flows import a_configuration

START = datetime(2026, 10, 1, tzinfo=UTC)
HOUR = timedelta(hours=1)
NOBODY = cast("CycleFlow", None)


def a_history(drift: str = "0", rate: str | None = None) -> TrialHistory:
    market = FakeTrialMarketHistoryAdapter(drift={"BTC": Decimal(drift)})
    if rate is not None:
        market.rates["BTC"] = Decimal(rate)
    until = START + 24 * HOUR
    return TrialHistory(
        {
            "BTC": TrialAssetHistory(
                "BTC",
                RULES,
                hourly=market.candles("BTC", CandleSpan.HOUR, START, until),
                funding=market.funding("BTC", START, until),
            )
        }
    )


def an_exchange(
    history: TrialHistory | None = None, configuration: FlowConfiguration | None = None
) -> ProcessMemoryTrialExchangeAdapter:
    return process_memory_trial_exchange_adapters(
        history or a_history(),
        configuration or a_configuration(),
        (TenantId.new(), FlowId.new()),
        (START, Decimal(1000), Decimal("0.1")),
    )


def opening(value: str = "200", asset: str = "BTC") -> ApprovedOpening:
    return ApprovedOpening(asset, TradeSide.LONG, Decimal(value), 2, (), ExitPlan())


def send(exchange: ProcessMemoryTrialExchangeAdapter, *outcomes: ApprovedOutcome) -> list[tuple[str, str]]:
    orders = [CycleOrder(NOBODY, outcome) for outcome in outcomes]
    return [(each.action, each.status) for each in exchange.execute(uuid4(), exchange.now(), orders)]


def test_the_closings_go_first_then_the_updates_then_the_openings() -> None:
    exchange = an_exchange()
    send(exchange, opening())
    update = ApprovedUpdate("BTC", ExitPlanChange(stop=Decimal(59000)), ())
    assert send(exchange, opening(), update, ApprovedClose("BTC")) == [
        ("chiusura", "eseguito"),
        ("aggiornamento", "non eseguito"),
        ("long", "eseguito"),
    ]


def test_an_update_moves_the_stop_and_the_target_or_removes_the_target() -> None:
    exchange = an_exchange()
    send(exchange, opening())
    send(exchange, ApprovedUpdate("BTC", ExitPlanChange(target=Decimal(70000), stop=Decimal(59000)), ()))
    assert exchange.account().exit_plans["BTC"] == ExitPlan(Decimal(70000), Decimal(59000))
    send(exchange, ApprovedUpdate("BTC", ExitPlanChange(remove_target=True), ()))
    assert exchange.account().exit_plans["BTC"] == ExitPlan(None, Decimal(59000))


def test_a_close_of_a_part_leaves_the_rest_and_a_close_without_a_position_says_so() -> None:
    exchange = an_exchange()
    assert send(exchange, ApprovedClose("BTC")) == [("chiusura", "non eseguito")]
    send(exchange, opening("600"))
    [before] = exchange.account().positions
    send(exchange, ApprovedClose("BTC", fraction=Decimal("0.5")))
    [after] = exchange.account().positions
    assert after.size == before.size / 2
    # One entry of the history for the position, once it is closed whole.
    assert exchange.closed() == ()
    send(exchange, ApprovedClose("BTC"))
    assert [each.reason for each in exchange.closed()] == [CloseReason.AGENT]


def test_an_asset_without_a_market_is_refused_and_has_no_limits() -> None:
    exchange = an_exchange()
    assert send(exchange, opening(asset="SOL")) == [("long", "non eseguito")]
    assert exchange.limits("SOL") is None
    limits = exchange.limits("BTC")
    assert limits is not None
    assert limits.max_leverage == 50


def test_the_positions_of_the_assets_out_of_the_universe_are_closed() -> None:
    exchange = an_exchange()
    send(exchange, opening())
    exchange.close_exits(("BTC", "SOL"))
    assert exchange.account().positions == ()
    assert [each.reason for each in exchange.closed()] == [CloseReason.UNIVERSE_EXIT]


def test_orders_at_limit_wait_and_fill_or_go_at_market_when_the_wait_ends() -> None:
    waiting = replace(a_configuration(), execution=ExecutionMode.LIMIT, limit_wait_minutes=15)
    exchange = an_exchange(configuration=waiting)
    assert send(exchange, opening()) == [("long", "in attesa")]
    assert exchange.account().positions == ()
    exchange.advance(START + 2 * HOUR)
    assert len(exchange.account().positions) == 1
    assert send(exchange, ApprovedClose("BTC")) == [("chiusura", "in attesa")]
    exchange.advance(START + 4 * HOUR)
    assert exchange.account().positions == ()
    assert [each.reason for each in exchange.closed()] == [CloseReason.AGENT]


def test_the_funding_of_the_hours_held_is_paid() -> None:
    exchange = an_exchange(a_history(rate="0.001"))
    send(exchange, opening())
    exchange.advance(START + 3 * HOUR)
    assert exchange.account().funding < 0


def test_the_stop_that_follows_the_price_rises_with_it() -> None:
    trailing = replace(a_configuration(), trailing_stop=TrailingStop(Decimal(1)))
    exchange = an_exchange(a_history(drift="100"), trailing)
    send(exchange, opening())
    exchange.advance(START + 5 * HOUR)
    first = exchange.account().exit_plans["BTC"].stop
    exchange.advance(START + 10 * HOUR)
    second = exchange.account().exit_plans["BTC"].stop
    assert first is not None
    assert second is not None
    assert second > first


def test_the_price_each_order_was_executed_at_is_kept_by_cycle_and_asset() -> None:
    exchange = an_exchange()
    send(exchange, ApprovedClose("BTC"))
    assert exchange.executed_prices() == {}
    send(exchange, opening())
    [position] = exchange.account().positions

    assert exchange.executed_prices() == {(START, "BTC"): position.entry_price}


def test_an_opening_filled_at_limit_belongs_to_the_cycle_that_sent_it() -> None:
    waiting = replace(a_configuration(), execution=ExecutionMode.LIMIT, limit_wait_minutes=15)
    exchange = an_exchange(configuration=waiting)
    send(exchange, opening())
    assert exchange.executed_prices() == {}

    exchange.advance(START + 2 * HOUR)
    [position] = exchange.account().positions
    send(exchange, ApprovedClose("BTC"))
    exchange.advance(START + 4 * HOUR)

    assert exchange.executed_prices() == {(START, "BTC"): position.entry_price}
    assert [each.opening.cycle for each in exchange.closed()] == [START]

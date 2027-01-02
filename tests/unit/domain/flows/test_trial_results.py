"""The equity and the statistics of a trial (R4.2.1, ADR le-prove-sono-entita-proprie-del-contesto-flows)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from autotrading.domain.flows.call_cost import CallCost
from autotrading.domain.flows.cycle_record import CycleOutcome
from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.flow_cost import CycleCost
from autotrading.domain.flows.loss_guard import LossReferences
from autotrading.domain.flows.statistics_period import TimeWindow
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.flows.trial_results import TrialCycle, TrialEquity, TrialResults, TrialStatistics
from tests.support.closings import a_closing

START = datetime(2026, 10, 1, tzinfo=UTC)


def _point(hour: int, unrealized: int, btc: int | None, capital: int = 1000) -> TrialEquity:
    snapshot = EquitySnapshot(
        uuid4(),
        START + timedelta(hours=hour),
        Decimal(capital),
        Decimal(0),
        Decimal(unrealized),
        Decimal(2),
        Decimal(1),
    )
    return TrialEquity(snapshot, None if btc is None else Decimal(btc))


def test_a_trial_without_equity_has_no_statistics() -> None:
    assert TrialStatistics.of(TrialResults((), ())) is None


def test_return_drawdown_costs_and_the_comparison_with_holding_btc() -> None:
    results = TrialResults((_point(0, 3, 1000), _point(1, 103, 1100), _point(2, -47, 900), _point(3, 53, 1200)), ())
    statistics = TrialStatistics.of(results)
    assert statistics is not None
    assert (statistics.return_percent, statistics.btc_return_percent) == (Decimal("5.20"), Decimal("20.00"))
    assert statistics.max_drawdown_percent > Decimal(13)
    assert (statistics.total_fees, statistics.funding, statistics.operations.operations) == (Decimal(2), Decimal(1), 0)


def test_without_prices_of_btc_there_is_no_comparison_and_without_capital_no_return() -> None:
    statistics = TrialStatistics.of(TrialResults((_point(0, 3, None, capital=0),), ()))
    assert statistics is not None
    assert (statistics.return_percent, statistics.btc_return_percent) == (None, None)


def test_the_loss_references_among_equities_in_memory_are_those_of_the_repository() -> None:
    equities = [point.snapshot for point in (_point(0, 0, None), _point(1, 100, None), _point(2, 50, None))]
    references = LossReferences.among(equities, START + timedelta(hours=1), START, START + timedelta(hours=2))
    assert (references.daily, references.peak) == (equities[1], equities[1])


def test_the_first_equity_of_the_day_counts_when_none_precedes_it() -> None:
    equities = [_point(5, 0, None).snapshot]
    references = LossReferences.among(equities, START, START + timedelta(hours=6), START + timedelta(hours=9))
    assert (references.daily, references.peak) == (equities[0], None)


def test_within_a_window_only_its_equity_and_the_positions_closed_in_it_are_left() -> None:
    inside = a_closing(TradeSide.LONG, "BTC", START + timedelta(hours=1), Decimal(1))
    outside = a_closing(TradeSide.LONG, "BTC", START, Decimal(1))
    results = TrialResults((_point(0, 0, None), _point(1, 5, None)), (outside, inside))

    shown = results.within(TimeWindow(START + timedelta(hours=1)))

    assert (shown.equity, shown.positions) == (results.equity[1:], (inside,))


def test_the_return_of_the_whole_trial_starts_from_the_virtual_money() -> None:
    results = TrialResults((_point(0, 3, None), _point(1, 53, None)), ())

    ranking = results.ranking(uuid4(), "alfa")

    assert ranking is not None
    statistics = TrialStatistics.of(results)
    assert statistics is not None
    assert ranking.return_percent == statistics.return_percent == Decimal("5.20")


def test_the_return_of_a_filtered_period_starts_from_its_first_point() -> None:
    results = TrialResults((_point(0, 3, None), _point(1, 101, None), _point(2, 211, None)), ())

    ranking = results.ranking(uuid4(), "alfa", TimeWindow(START + timedelta(hours=1)))

    assert ranking is not None
    assert ranking.return_percent == Decimal("10.00")


def test_a_period_ending_early_still_holds_the_start_of_the_trial_and_its_money() -> None:
    results = TrialResults((_point(0, 3, None), _point(1, 103, None), _point(2, 213, None)), ())

    ranking = results.ranking(uuid4(), "alfa", TimeWindow(until=START + timedelta(hours=2)))

    assert ranking is not None
    assert ranking.return_percent == Decimal("10.20")


def test_a_period_counts_only_the_model_calls_of_its_cycles() -> None:
    calls = tuple(CycleCost(START + timedelta(hours=hour), CallCost(10, 10, Decimal(hour + 1))) for hour in (0, 1))
    results = TrialResults((_point(0, 3, None), _point(1, 101, None)), (), calls)
    later = TimeWindow(START + timedelta(hours=1))

    ranking = results.ranking(uuid4(), "alfa", later)

    assert results.within(later).costs == calls[1:]
    assert ranking is not None
    assert ranking.statistics.model_cost_usd == Decimal(2)
    statistics = TrialStatistics.of(results)
    assert statistics is not None
    assert statistics.operations.model_cost_usd == Decimal(3)


def test_the_cost_of_a_cycle_is_unknown_without_a_call_or_without_a_price() -> None:
    priced = TrialCycle(START, CycleOutcome.COMPLETED, cost=CallCost(10, 10, Decimal("0.5")))
    unpriced = TrialCycle(START, CycleOutcome.COMPLETED, cost=CallCost(10, 10, None))

    assert (priced.model_cost_usd, unpriced.model_cost_usd) == (Decimal("0.5"), None)
    assert TrialCycle(START, CycleOutcome.COMPLETED).model_cost_usd is None


def test_a_trial_without_points_in_the_period_has_no_row() -> None:
    results = TrialResults((_point(0, 3, None),), ())

    assert results.ranking(uuid4(), "alfa", TimeWindow(START + timedelta(hours=1))) is None

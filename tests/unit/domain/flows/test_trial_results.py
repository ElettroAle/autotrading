"""The equity and the statistics of a trial (R4.2.1, ADR le-prove-sono-entita-proprie-del-contesto-flows)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.loss_guard import LossReferences
from autotrading.domain.flows.trial_results import TrialEquity, TrialResults, TrialStatistics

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

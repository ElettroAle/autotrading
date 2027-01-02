"""The past market of a trial: nothing after the instant is seen (R4.2.2, ADR
candele-orarie-e-funding-scaricati-una-volta-per-la-prova).
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from autotrading.domain.flows.asset_universe import AssetUniverse
from autotrading.domain.flows.trial_history import (
    CandleSpan,
    TrialAssetHistory,
    TrialCandle,
    TrialFunding,
    TrialHistory,
)
from autotrading.domain.flows.trial_universe import universe_at
from tests.fakes.trial_market_history import RULES, candle

TEN = datetime(2026, 10, 1, 10, 0, tzinfo=UTC)
HOUR = timedelta(hours=1)


def history() -> TrialAssetHistory:
    hourly = tuple(candle(TEN + HOUR * offset, str(100 + offset)) for offset in (-2, -1, 0, 1))
    funding = tuple(TrialFunding(TEN + HOUR * offset, Decimal(offset + 2)) for offset in (-1, 0, 1))
    return TrialAssetHistory("BTC", RULES, hourly=hourly, funding=funding)


def test_at_ten_only_the_candles_closed_by_ten_are_seen() -> None:
    seen = history().closed(CandleSpan.HOUR, TEN)
    assert [each.opened_at for each in seen] == [TEN - 2 * HOUR, TEN - HOUR]
    assert history().last_close(TEN) == Decimal(99)


def test_the_next_order_gets_the_open_of_the_first_candle_from_the_instant_on() -> None:
    assert history().next_open(TEN) == Decimal(100)
    assert history().next_open(TEN + timedelta(minutes=30)) == Decimal(101)


def test_after_the_last_candle_the_price_is_the_last_close_and_before_any_there_is_none() -> None:
    assert history().next_open(TEN + 5 * HOUR) == Decimal(101)
    assert history().last_close(TEN - 3 * HOUR) is None
    assert TrialAssetHistory("ETH", RULES).next_open(TEN) is None


def test_the_candles_between_two_instants_and_the_rates_after_one() -> None:
    assert [each.opened_at for each in history().between(TEN, TEN + HOUR)] == [TEN]
    assert [each.paid_at for each in history().funding_between(TEN - HOUR, TEN + HOUR)] == [TEN, TEN + HOUR]


def test_the_funding_rate_of_an_instant_is_the_last_published_by_it() -> None:
    assert history().last_funding_rate(TEN) == Decimal(2)
    assert history().last_funding_rate(TEN - 2 * HOUR) == Decimal(0)


def test_a_day_candle_lasts_a_day() -> None:
    assert (CandleSpan.DAY.duration, CandleSpan.HOUR.duration) == (timedelta(days=1), HOUR)


def _days(asset: str, volumes: dict[int, int]) -> TrialAssetHistory:
    daily = tuple(
        TrialCandle(
            datetime(2026, 10, day, tzinfo=UTC), Decimal(1), Decimal(1), Decimal(1), Decimal(1), Decimal(volume)
        )
        for day, volume in sorted(volumes.items())
    )
    return TrialAssetHistory(asset, RULES, daily=daily)


def test_the_universe_of_a_day_uses_only_the_volumes_known_by_then() -> None:
    market = TrialHistory(
        {
            "A": _days("A", dict.fromkeys(range(1, 11), 100)),
            "B": _days("B", {**dict.fromkeys(range(1, 10), 1), 10: 90000}),
            "C": _days("C", {}),
        }
    )
    universe = AssetUniverse(size=1, volume_days=7, minimum_age_days=1)
    assert universe_at(universe, market, datetime(2026, 10, 10, tzinfo=UTC)) == ("A",)
    assert universe_at(universe, market, datetime(2026, 10, 11, tzinfo=UTC)) == ("B",)


def test_an_asset_unknown_has_no_history() -> None:
    assert TrialHistory({}).of("BTC") is None


def test_the_longer_candles_are_the_blocks_of_the_grid_closed_and_whole_from_their_start() -> None:
    first = datetime(2026, 10, 1, 1, tzinfo=UTC)
    hourly = tuple(
        TrialCandle(
            first + index * timedelta(hours=1),
            Decimal(10 + index),
            Decimal(20 + index),
            Decimal(index),
            Decimal(15 + index),
            Decimal(1),
        )
        for index in range(11)
    )
    history = TrialAssetHistory("BTC", RULES, hourly=hourly)

    blocks = history.closed_blocks(timedelta(hours=4), datetime(2026, 10, 1, 11, tzinfo=UTC))

    # The block of midnight lacks its first hour and the one of 08:00 is still forming at 11:00.
    assert blocks == (
        TrialCandle(
            datetime(2026, 10, 1, 4, tzinfo=UTC), Decimal(13), Decimal(26), Decimal(3), Decimal(21), Decimal(4)
        ),
    )

"""The past market of a trial as the indicators read it: never anything after its clock (R4.2.2)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from autotrading.adapters.outbound.process_memory.composition import process_memory_trial_market_data_adapters
from autotrading.application.sources.errors import SourceUnavailableError, TimeframeNotSupportedError
from autotrading.domain.flows.trial_history import CandleSpan, TrialAssetHistory, TrialHistory
from autotrading.domain.sources.timeframe import Timeframe
from tests.fakes.trial_market_history import RULES, FakeTrialMarketHistoryAdapter
from tests.support.platform import Platform

START = datetime(2026, 10, 1, tzinfo=UTC)
HOUR = timedelta(hours=1)
NOW = START + 5 * HOUR


def a_market() -> tuple[TrialHistory, FakeTrialMarketHistoryAdapter]:
    fake = FakeTrialMarketHistoryAdapter(drift={"BTC": Decimal(10)}, rates={"BTC": Decimal("0.0001")})
    hourly = fake.candles("BTC", CandleSpan.HOUR, START, START + 24 * HOUR)
    funding = fake.funding("BTC", START, START + 24 * HOUR)
    history = TrialHistory(
        {
            "BTC": TrialAssetHistory("BTC", RULES, hourly=hourly, funding=funding),
            "ETH": TrialAssetHistory("ETH", RULES),
        }
    )
    return history, fake


def test_the_candles_and_the_price_stop_at_the_clock_of_the_trial() -> None:
    history, _ = a_market()
    declaration = Platform().source_systems.market.indicators_declaration()
    market, reads = process_memory_trial_market_data_adapters(history, lambda: NOW, declaration)
    assert market.declaration() == market.indicators_declaration() == declaration
    assert market.timeframes() == (Timeframe(60), Timeframe(240), Timeframe(1440))
    candles = market.candles("BTC", Timeframe(60), 100, NOW + 10 * HOUR)
    assert len(candles) == 5
    snapshot = market.snapshot("BTC")
    assert (snapshot.mid, snapshot.funding_rate) == (Decimal(60040), Decimal("0.0001"))
    assert reads.read_all({"b": lambda: 2, "a": lambda: 1}) == {"b": 2, "a": 1}


def test_what_the_past_does_not_hold_is_unavailable() -> None:
    history, _ = a_market()
    declaration = Platform().source_systems.market.indicators_declaration()
    market, _ = process_memory_trial_market_data_adapters(history, lambda: NOW, declaration)
    with pytest.raises(TimeframeNotSupportedError):
        market.candles("BTC", Timeframe(7), 1, NOW)
    for asset in ("SOL", "ETH"):
        with pytest.raises(SourceUnavailableError):
            market.snapshot(asset)


def test_the_current_values_of_every_asset_are_those_at_the_clock_of_the_trial() -> None:
    history, _ = a_market()
    declaration = Platform().source_systems.market.indicators_declaration()
    only_btc = TrialHistory({"BTC": history.assets["BTC"]})
    market, _ = process_memory_trial_market_data_adapters(only_btc, lambda: NOW, declaration)

    assert market.snapshots() == {"BTC": market.snapshot("BTC")}


def test_the_candles_of_four_hours_are_made_of_the_hourly_ones_closed_by_the_clock() -> None:
    history, _ = a_market()
    declaration = Platform().source_systems.market.indicators_declaration()
    market, _ = process_memory_trial_market_data_adapters(history, lambda: NOW, declaration)
    hourly = market.candles("BTC", Timeframe(60), 100, NOW)

    [block] = market.candles("BTC", Timeframe(240), 100, NOW)

    assert (block.closed_at, block.close) == (START + 4 * HOUR, hourly[3].close)
    assert block.volume == sum((candle.volume for candle in hourly[:4]), Decimal(0))
    assert (block.high, block.low) == (max(c.high for c in hourly[:4]), min(c.low for c in hourly[:4]))


def test_the_prices_of_the_forecasts_are_the_closes_of_the_days_asked_up_to_the_clock() -> None:
    history, _ = a_market()
    declaration = Platform().source_systems.market.indicators_declaration()
    market, _ = process_memory_trial_market_data_adapters(history, lambda: NOW, declaration)

    points = market.history("BTC", 7, NOW + 10 * HOUR)

    assert [point.at for point in points] == [START + hours * HOUR for hours in range(1, 6)]
    assert points[-1].price == market.current_price("BTC")
    assert market.daily_history("BTC", 7, NOW) == ()

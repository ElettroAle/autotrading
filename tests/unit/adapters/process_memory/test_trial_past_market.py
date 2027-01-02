"""The past market of a trial as the indicators read it: never anything after its clock (R4.2.2)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from autotrading.adapters.outbound.process_memory.composition import (
    process_memory_trial_market_data_adapters,
    process_memory_trial_silence_adapters,
)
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
    assert Timeframe(60) in market.timeframes()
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


def test_a_trial_sends_no_notice_and_records_no_cycle_of_the_flow() -> None:
    suspended, reduced, blocked, waiting, executions, cycles = process_memory_trial_silence_adapters()
    flow_id = uuid4()
    suspended.execute(flow_id, "alfa", "motivo")
    reduced.execute(flow_id, "alfa", "BTC", Decimal(2), Decimal(1))
    blocked.execute(flow_id, "alfa", "BTC", "motivo")
    waiting.execute(flow_id)
    executions.execute(object())
    assert cycles.claim(flow_id, NOW)

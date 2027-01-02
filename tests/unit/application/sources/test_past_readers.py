"""The adapters whose sources have a past, and the sentiment as it was at an instant (R4.2.1)."""

from datetime import UTC, datetime, timedelta

import pytest

from autotrading.application.sources.errors import SourceUnavailableError
from autotrading.application.sources.past_readers import PastSystems, past_readers_of
from autotrading.application.sources.ports import SourceRequest
from autotrading.application.sources.read_past_sentiment import ReadPastSentimentUseCase
from autotrading.application.sources.source_readers import PriceSystems
from autotrading.domain.sources.sentiment_index import SentimentIndex
from tests.fakes.forecast_repository import InMemoryForecastRepositoryAdapter
from tests.fakes.market_data import FakeMarketDataAdapter
from tests.fakes.parallel_reads import FakeParallelReadsAdapter
from tests.fakes.price_forecaster import FakePriceForecasterAdapter
from tests.fakes.price_history import FakePriceHistoryAdapter
from tests.fakes.sentiment_history import FakeSentimentHistoryAdapter

NOW = datetime(2026, 10, 2, 10, tzinfo=UTC)
DAY = timedelta(days=1)


def asked_at(at: datetime) -> SourceRequest:
    return SourceRequest(None, None, frozendict({}), at)


def test_the_sources_with_a_past_are_indicators_pivots_forecast_and_the_sentiment_with_history() -> None:
    priced = PriceSystems(
        FakeMarketDataAdapter(),
        FakePriceHistoryAdapter(),
        FakeParallelReadsAdapter(),
        FakePriceForecasterAdapter(),
        InMemoryForecastRepositoryAdapter(),
    )
    past = PastSystems(priced, FakeSentimentHistoryAdapter())

    assert set(past_readers_of(past, 60)) == {
        ("indicatori", "Hyperliquid"),
        ("pivot", "Hyperliquid"),
        ("forecast", "Prophet"),
        ("sentiment", "alternative.me"),
    }


def test_the_sentiment_of_an_instant_is_the_latest_published_by_then() -> None:
    today = datetime(2026, 10, 2, tzinfo=UTC)
    indices = [
        SentimentIndex(44, "domani", today + DAY),
        SentimentIndex(20, "ieri", today - DAY),
        SentimentIndex(33, "oggi", today),
    ]

    [value] = ReadPastSentimentUseCase(FakeSentimentHistoryAdapter(indices)).execute(asked_at(NOW))

    assert (value.reference_at, value.values["valore"], value.values["classificazione"]) == (today, "33", "oggi")


def test_before_the_first_index_the_source_has_no_data() -> None:
    history = FakeSentimentHistoryAdapter([SentimentIndex(33, "oggi", NOW + DAY)])

    with pytest.raises(SourceUnavailableError):
        ReadPastSentimentUseCase(history).execute(asked_at(NOW))

"""What a trial reads and does not keep: the history of a sentiment asked once, and no forecast (R4.2.1)."""

from datetime import UTC, datetime
from typing import cast

from autotrading.adapters.outbound.process_memory.composition import (
    process_memory_sentiment_history_adapters,
    process_memory_trial_forecast_adapters,
)
from autotrading.domain.sources.price_forecast import PriceForecast
from autotrading.domain.sources.sentiment_index import SentimentIndex
from tests.fakes.sentiment_history import FakeSentimentHistoryAdapter

NOW = datetime(2026, 10, 1, tzinfo=UTC)


def test_the_history_of_the_sentiment_is_asked_once_and_remembered() -> None:
    provider = FakeSentimentHistoryAdapter([SentimentIndex(20, "Paura", NOW)])
    remembered = process_memory_sentiment_history_adapters(provider)

    assert remembered.declaration() == provider.declaration()
    assert list(remembered.daily_indices()) == list(remembered.daily_indices()) == provider.indices
    assert provider.asked == 1


def test_the_forecasts_of_a_trial_are_kept_nowhere() -> None:
    forecasts = process_memory_trial_forecast_adapters()
    forecast = cast("PriceForecast", None)

    forecasts.add(forecast)
    forecasts.record_actual(forecast)

    assert forecasts.expired_without_actual(NOW) == []

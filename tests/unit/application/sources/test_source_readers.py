from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from autotrading.application.sources.errors import SourceUnavailableError
from autotrading.application.sources.ports import SourceRequest
from autotrading.application.sources.source_readers import readers_of
from tests.fakes.forecast_repository import InMemoryForecastRepositoryAdapter
from tests.fakes.market_data import FakeMarketDataAdapter
from tests.fakes.parallel_reads import FakeParallelReadsAdapter
from tests.fakes.social import API_KEY, FakeSocialAdapter, SocialAsked
from tests.fakes.volumes import FakeVolumesAdapter, VolumesAsked
from tests.fakes.whale_transfers import FakeWhaleTransfersAdapter
from tests.support.source_selections import platform_systems

NOW = datetime(2026, 11, 19, 10, 0, tzinfo=UTC)


def test_every_adapter_of_every_source_has_its_reader_by_the_name_it_declares() -> None:
    readers = readers_of(platform_systems(), InMemoryForecastRepositoryAdapter(), FakeParallelReadsAdapter(), 15)

    assert sorted(readers) == [
        ("forecast", "Prophet"),
        ("indicatori", "Hyperliquid"),
        ("notizie", "RSS"),
        ("pivot", "Hyperliquid"),
        ("sentiment", "CoinMarketCap"),
        ("sentiment", "alternative.me"),
    ]


def test_the_indicators_read_the_candles_of_the_interval_given() -> None:
    systems = platform_systems()
    market = systems.market
    assert isinstance(market, FakeMarketDataAdapter)

    reads = FakeParallelReadsAdapter()

    readers_of(systems, InMemoryForecastRepositoryAdapter(), reads, 60)["indicatori", "Hyperliquid"].execute(
        SourceRequest(uuid4(), "BTC", {"lunghezza_serie": 5}, NOW)
    )

    assert [label for _, label, _ in market.requests] == ["1h", "4h"]
    assert reads.groups == [("short", "long", "snapshot")]


def test_the_forecast_is_recorded_for_the_flow_that_reads_it() -> None:
    forecasts = InMemoryForecastRepositoryAdapter()
    flow_id = uuid4()

    readers_of(platform_systems(), forecasts, FakeParallelReadsAdapter(), 15)["forecast", "Prophet"].execute(
        SourceRequest(flow_id, "BTC", {"profondita_storico_giorni": 7}, NOW)
    )

    assert {forecast.flow_id for forecast in forecasts.forecasts} == {flow_id}


def test_every_provider_of_the_large_transfers_reads_the_last_cycle_interval() -> None:
    whales = FakeWhaleTransfersAdapter("Balene")
    systems = replace(platform_systems(), whales=(whales,))

    readers_of(systems, InMemoryForecastRepositoryAdapter(), FakeParallelReadsAdapter(), 30)["whale", "Balene"].execute(
        SourceRequest(uuid4(), None, {"soglia_usd": 1_000_000}, NOW)
    )

    assert [(asked.since, asked.until) for asked in whales.asked] == [(NOW - timedelta(minutes=30), NOW)]


def test_every_exchange_of_the_volumes_reads_the_asset_over_the_cycle_interval() -> None:
    exchanges = (FakeVolumesAdapter("Borsa"), FakeVolumesAdapter("Mercato"))
    systems = replace(platform_systems(), volumes=exchanges)
    readers = readers_of(systems, InMemoryForecastRepositoryAdapter(), FakeParallelReadsAdapter(), 30)

    for exchange in exchanges:
        readers["volumi", exchange.name].execute(SourceRequest(uuid4(), "BTC", {}, NOW))

    assert [exchange.asked for exchange in exchanges] == [[VolumesAsked("BTC", 30)], [VolumesAsked("BTC", 30)]]


def test_every_social_provider_reads_the_asset_with_its_number_of_posts_and_the_credentials() -> None:
    providers = (FakeSocialAdapter("Sociale"), FakeSocialAdapter("Altro"))
    systems = replace(platform_systems(), socials=providers)
    readers = readers_of(systems, InMemoryForecastRepositoryAdapter(), FakeParallelReadsAdapter(), 30)
    key = {API_KEY.name: "K-SOCIAL"}

    for provider in providers:
        with pytest.raises(SourceUnavailableError):
            readers["social", provider.name].execute(SourceRequest(uuid4(), "BTC", {"numero_messaggi": 3}, NOW, key))

    assert [provider.asked for provider in providers] == [[SocialAsked("BTC", 3, key)], [SocialAsked("BTC", 3, key)]]

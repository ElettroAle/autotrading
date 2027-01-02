from dataclasses import dataclass

from autotrading.application.sources.collect_source import Reader
from autotrading.application.sources.forecast_asset import ForecastAssetUseCase
from autotrading.application.sources.list_sources import SourceSystems
from autotrading.application.sources.ports import (
    ForecastRepositoryPort,
    MarketDataPort,
    ParallelReadsPort,
    PriceForecasterPort,
    PriceHistoryPort,
    SourceReaderPort,
)
from autotrading.application.sources.read_forecast import ReadForecastUseCase
from autotrading.application.sources.read_indicators import ReadIndicatorsUseCase
from autotrading.application.sources.read_news import ReadNewsUseCase
from autotrading.application.sources.read_pivots import ReadPivotsUseCase
from autotrading.application.sources.read_sentiment import ReadSentimentUseCase
from autotrading.application.sources.read_social import ReadSocialUseCase
from autotrading.application.sources.read_volumes import ReadVolumesUseCase
from autotrading.application.sources.read_whale_transfers import ReadWhaleTransfersUseCase
from autotrading.domain.sources.forecast import FORECAST
from autotrading.domain.sources.indicators import INDICATORS
from autotrading.domain.sources.news import NEWS
from autotrading.domain.sources.pivots import PIVOTS
from autotrading.domain.sources.sentiment import SENTIMENT
from autotrading.domain.sources.social import SOCIAL
from autotrading.domain.sources.volumes import VOLUMES
from autotrading.domain.sources.whale import WHALE


@dataclass(frozen=True, slots=True)
class PriceSystems:
    """What the sources computed from the prices are read from: the market, the history of the prices, how its readings
    are asked, the forecasting model and where its forecasts go.
    """

    market: MarketDataPort
    prices: PriceHistoryPort
    reads: ParallelReadsPort
    forecaster: PriceForecasterPort
    forecasts: ForecastRepositoryPort


def price_readers_of(systems: PriceSystems, cycle_minutes: int) -> dict[Reader, SourceReaderPort]:
    """The readers of forecast, indicators and pivots, on the market of the cycles or on that of a trial."""
    forecasting = ForecastAssetUseCase(systems.prices, systems.forecaster, systems.forecasts)
    return {
        (FORECAST.name, systems.forecaster.declaration().name): ReadForecastUseCase(forecasting),
        (INDICATORS.name, systems.market.indicators_declaration().name): ReadIndicatorsUseCase(
            systems.market, systems.reads, cycle_minutes
        ),
        (PIVOTS.name, systems.market.declaration().name): ReadPivotsUseCase(systems.market),
    }


def readers_of(
    systems: SourceSystems, forecasts: ForecastRepositoryPort, reads: ParallelReadsPort, cycle_minutes: int
) -> dict[Reader, SourceReaderPort]:
    """The reader of every adapter of every source, by the source and the name the adapter declares: the same for the
    cycles and for the trials (R4.1.1, R6.3.1, ADR prova-di-un-adapter-di-fonte-nel-worker).

    The indicators read candles of the cycle interval, with the market readings of an asset asked together (ADR
    letture-di-mercato-di-un-asset-in-parallelo), the large transfers and the aggressive trades of the volumes its last
    interval (R1.3.3, R5.1.1, R5.1.2); the forecasts are recorded only for a flow (R1.3.5).
    """
    readers: dict[Reader, SourceReaderPort] = {
        (SENTIMENT.name, sentiment.declaration().name): ReadSentimentUseCase(sentiment)
        for sentiment in systems.sentiments
    }
    readers[NEWS.name, systems.news.declaration().name] = ReadNewsUseCase(systems.news)
    priced = PriceSystems(systems.market, systems.prices, reads, systems.forecaster, forecasts)
    readers.update(price_readers_of(priced, cycle_minutes))
    for whales in systems.whales:
        readers[WHALE.name, whales.declaration().name] = ReadWhaleTransfersUseCase(whales, cycle_minutes)
    for volumes in systems.volumes:
        readers[VOLUMES.name, volumes.declaration().name] = ReadVolumesUseCase(volumes, cycle_minutes)
    for social in systems.socials:
        readers[SOCIAL.name, social.declaration().name] = ReadSocialUseCase(social)
    return readers

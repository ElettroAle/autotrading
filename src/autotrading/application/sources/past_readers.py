from dataclasses import dataclass

from autotrading.application.sources.collect_source import Reader
from autotrading.application.sources.ports import SentimentHistoryPort, SourceReaderPort
from autotrading.application.sources.read_past_sentiment import ReadPastSentimentUseCase
from autotrading.application.sources.source_readers import PriceSystems, price_readers_of
from autotrading.domain.sources.sentiment import SENTIMENT


@dataclass(frozen=True, slots=True)
class PastSystems:
    """What keeps the past of a source: the prices of the trial, with its market and where its forecasts would go, and
    the history of a sentiment provider.
    """

    priced: PriceSystems
    sentiment: SentimentHistoryPort


def past_readers_of(past: PastSystems, cycle_minutes: int) -> dict[Reader, SourceReaderPort]:
    """The reader of every adapter whose source has a past, by the source and the name the adapter declares (R4.2.1,
    ADR prove-dei-flussi-discrezionali).
    """
    return {
        **price_readers_of(past.priced, cycle_minutes),
        (SENTIMENT.name, past.sentiment.declaration().name): ReadPastSentimentUseCase(past.sentiment),
    }

from autotrading.application.sources.ports import SentimentPort, SourceRequest
from autotrading.domain.sources.sentiment_index import SentimentIndex
from autotrading.domain.sources.source_sample import SourceValue


class ReadSentimentUseCase:
    """Reads the Fear & Greed index of one provider; the data refers to the update the provider published (R1.3.6)."""

    def __init__(self, sentiment: SentimentPort) -> None:
        self._sentiment = sentiment

    def execute(self, command: SourceRequest) -> tuple[SourceValue]:
        # The index is of the whole market: of the request it needs only the credentials of the adapter (R4.1.2).
        return (value_of(self._sentiment.read_index(command.credentials)),)


def value_of(index: SentimentIndex) -> SourceValue:
    """An index as the agent reads it, referred to the update the provider published."""
    values = {
        "valore": str(index.value),
        "classificazione": index.classification,
        "aggiornato_alle": index.updated_at.isoformat(),
    }
    return SourceValue(index.updated_at, values)

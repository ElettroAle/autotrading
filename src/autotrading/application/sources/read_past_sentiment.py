from autotrading.application.sources.errors import SourceUnavailableError
from autotrading.application.sources.ports import SentimentHistoryPort, SourceRequest
from autotrading.application.sources.read_sentiment import value_of
from autotrading.domain.sources.source_sample import SourceValue


class ReadPastSentimentUseCase:
    """The Fear & Greed index a provider had published at a past instant: its latest by then (R4.2.1)."""

    def __init__(self, history: SentimentHistoryPort) -> None:
        self._history = history

    def execute(self, command: SourceRequest) -> tuple[SourceValue]:
        published = [index for index in self._history.daily_indices() if index.updated_at <= command.now]
        if not published:
            raise SourceUnavailableError(self._history.declaration().name)
        return (value_of(max(published, key=lambda index: index.updated_at)),)

from collections.abc import Sequence

from autotrading.application.sources.ports import SentimentHistoryPort
from autotrading.domain.sources.sentiment_index import SentimentIndex
from autotrading.domain.sources.source_adapter_declaration import SourceAdapterDeclaration


class ProcessMemorySentimentHistoryAdapter(SentimentHistoryPort):
    """The history of a sentiment provider asked once and remembered for the trial that reads it instant by instant."""

    def __init__(self, history: SentimentHistoryPort) -> None:
        self._history = history
        self._indices: tuple[SentimentIndex, ...] | None = None

    def declaration(self) -> SourceAdapterDeclaration:
        return self._history.declaration()

    def daily_indices(self) -> Sequence[SentimentIndex]:
        if self._indices is None:
            self._indices = tuple(self._history.daily_indices())
        return self._indices

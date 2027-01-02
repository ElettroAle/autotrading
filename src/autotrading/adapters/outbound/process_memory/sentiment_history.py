import threading
from collections.abc import Callable, Sequence

from autotrading.application.sources.ports import SentimentHistoryPort
from autotrading.domain.sources.sentiment_index import SentimentIndex
from autotrading.domain.sources.source_adapter_declaration import SourceAdapterDeclaration


class _SentimentHistoryStore:
    """The history of one provider, read once: whoever asks while it is being read waits for it. A read that fails
    keeps nothing.
    """

    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._indices: tuple[SentimentIndex, ...] | None = None

    def kept_or_read(self, read: Callable[[], Sequence[SentimentIndex]]) -> tuple[SentimentIndex, ...]:
        with self._guard:
            if self._indices is None:
                self._indices = tuple(read())
            return self._indices


class ProcessMemorySentimentHistoryAdapter(SentimentHistoryPort):
    """The history of a sentiment provider asked once and remembered for the trial that reads it instant by instant."""

    def __init__(self, history: SentimentHistoryPort, store: _SentimentHistoryStore) -> None:
        self._history = history
        self._store = store

    def declaration(self) -> SourceAdapterDeclaration:
        return self._history.declaration()

    def daily_indices(self) -> Sequence[SentimentIndex]:
        return self._store.kept_or_read(self._history.daily_indices)

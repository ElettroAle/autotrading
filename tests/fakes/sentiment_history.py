import threading
from collections.abc import Sequence
from dataclasses import dataclass, field

from autotrading.application.sources.errors import SourceUnavailableError
from autotrading.domain.sources.sentiment_index import SentimentIndex
from autotrading.domain.sources.source_adapter_declaration import SourceAdapterDeclaration

NAME = "alternative.me"


@dataclass
class FakeSentimentHistoryAdapter:
    """The past of a Fear & Greed provider: the indices the test publishes, counting how often they are asked."""

    indices: list[SentimentIndex] = field(default_factory=list)
    reachable: bool = True
    asked: int = 0
    # Set when the provider is asked, then waited for before it answers.
    before_answering: tuple[threading.Event, threading.Event] | None = None

    def declaration(self) -> SourceAdapterDeclaration:
        return SourceAdapterDeclaration(NAME, f"indice di {NAME}", (), (), offers_history=True)

    def daily_indices(self) -> Sequence[SentimentIndex]:
        self.asked += 1
        if self.before_answering is not None:
            asking, answer = self.before_answering
            asking.set()
            answer.wait(timeout=5)
        if not self.reachable:
            raise SourceUnavailableError(NAME)
        return self.indices

"""Fake of the exclusion of the orders on the assets of the accounts: what is held now and what was held."""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID


class InMemoryAssetOrdersExclusionAdapter:
    def __init__(self) -> None:
        self.holding: list[tuple[UUID, str]] = []
        self.held: list[tuple[UUID, str]] = []

    @contextmanager
    def hold(self, account_id: UUID, asset: str) -> Iterator[None]:
        # The real lock would wait on itself: taking it twice is a fault of the caller.
        assert (account_id, asset) not in self.holding
        self.holding.append((account_id, asset))
        self.held.append((account_id, asset))
        try:
            yield
        finally:
            self.holding.remove((account_id, asset))

"""Fake of the closing of the assets that left the automatic universe of a flow (R7.2.4)."""

from autotrading.application.flows.ports import UniverseExits


class FakeUniverseExitClosingAdapter:
    def __init__(self) -> None:
        self.exits: list[UniverseExits] = []

    def execute(self, exits: UniverseExits) -> object:
        self.exits.append(exits)
        return ()

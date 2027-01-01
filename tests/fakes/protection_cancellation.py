"""Fake of the cancellation of the protections a closing leaves on the exchange (R3.1.2)."""

from uuid import UUID

from autotrading.application.flows.ports import ProtectedPosition


class FakeProtectionCancellationAdapter:
    def __init__(self) -> None:
        self.cancelled: list[ProtectedPosition] = []
        # The flow whose protections alone were asked to go, none for every one of the position.
        self.of_flows: list[UUID | None] = []

    def execute(self, position: ProtectedPosition, of_flow: UUID | None = None) -> None:
        self.cancelled.append(position)
        self.of_flows.append(of_flow)

from dataclasses import dataclass
from uuid import UUID

from autotrading.application.orders.ports import (
    ManualClosingRecorderPort,
    PositionClosingPort,
    WaitingOrdersCancellationPort,
)
from autotrading.domain.orders.closing_share import ClosingShare
from autotrading.domain.orders.order_outcome import OrderOutcome
from autotrading.domain.tenancy.user_id import UserId


@dataclass(frozen=True, slots=True)
class ClosePositionCommand:
    account_id: UUID
    coin: str
    user_id: UserId
    # The percentage of the position to close, from 1 to 100: none is the whole position (R5.4.1).
    percent: int | None = None


class ClosePositionUseCase:
    """A user closes a position of an account of the tenant, whenever they want (R0.3.2).

    The worker holds the credentials and checks, under row level security, that the account belongs to the tenant:
    an account of another tenant is not found before anything is opened (ADR 0023). What the exchange executed then
    enters the history of the flow that trades the asset (ADR 0061).

    The orders at limit still waiting on the asset are cancelled before, with nothing sent to the market: what they
    executed closes with the position (R1.5.6, ADR ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti).

    A close of a part of the position takes the percentage the user gives, refused outside 1 to 100 before anything is
    asked; the position stays open, so it enters no history (R5.4.1, ADR chiusura-parziale-in-percentuale).
    """

    def __init__(
        self,
        closing: PositionClosingPort,
        history: ManualClosingRecorderPort,
        waiting: WaitingOrdersCancellationPort,
    ) -> None:
        self._closing = closing
        self._history = history
        self._waiting = waiting

    def execute(self, command: ClosePositionCommand) -> OrderOutcome:
        share = ClosingShare.of(command.percent)
        coin = command.coin.strip()
        # A manual command closes for no flow: what it executes is of the flow holding the asset (ADR 0063).
        self._waiting.cancel_on(command.account_id, coin)
        outcome = self._closing.close(command.account_id, coin, command.user_id, None, share)
        if share.is_whole:
            self._history.execute(command.account_id, coin, outcome)
        return outcome

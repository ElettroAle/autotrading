from dataclasses import replace
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from autotrading.application.orders.close_position import ClosePositionCommand, ClosePositionUseCase
from autotrading.application.orders.errors import NoOpenPositionError
from autotrading.domain.orders.closing_share import WHOLE_POSITION, ClosingShare
from autotrading.domain.orders.errors import ClosingPercentOutOfRangeError
from autotrading.domain.orders.order import OrderStatus
from autotrading.domain.orders.order_outcome import OrderOutcome
from autotrading.domain.tenancy.user_id import UserId
from tests.fakes.waiting_order_runs import FakeWaitingOrdersAdapter

ANNA = UserId("oid-anna")


class RecordingClosing:
    def __init__(self, outcome: OrderOutcome | None = None) -> None:
        self.requests: list[tuple[UUID, str, UserId, UUID | None]] = []
        self.shares: list[ClosingShare] = []
        self._outcome = outcome

    def close(
        self, account_id: UUID, coin: str, user_id: UserId, flow_id: UUID | None, share: ClosingShare = WHOLE_POSITION
    ) -> OrderOutcome:
        self.requests.append((account_id, coin, user_id, flow_id))
        self.shares.append(share)
        if self._outcome is not None:
            return self._outcome
        return OrderOutcome(uuid4(), OrderStatus.UNKNOWN, coin)


class RefusingClosing:
    def close(
        self,
        account_id: UUID,  # noqa: ARG002 - no position anywhere
        coin: str,
        user_id: UserId,  # noqa: ARG002 - no position anywhere
        flow_id: UUID | None,  # noqa: ARG002 - no position anywhere
        share: ClosingShare = WHOLE_POSITION,  # noqa: ARG002 - no position anywhere
    ) -> OrderOutcome:
        raise NoOpenPositionError(coin)


class RecordedHistory:
    def __init__(self) -> None:
        self.closings: list[tuple[UUID, str, OrderOutcome]] = []

    def execute(self, account_id: UUID, asset: str, fill: OrderOutcome) -> None:
        self.closings.append((account_id, asset, fill))


def test_the_worker_is_asked_to_close_for_the_user_who_asked_and_for_no_flow() -> None:
    closing, account_id = RecordingClosing(), uuid4()

    outcome = ClosePositionUseCase(closing, RecordedHistory(), FakeWaitingOrdersAdapter()).execute(
        ClosePositionCommand(account_id, " BTC ", ANNA)
    )

    assert closing.requests == [(account_id, "BTC", ANNA, None)]
    assert (outcome.status, outcome.coin) == (OrderStatus.UNKNOWN, "BTC")


def test_the_coin_keeps_its_case() -> None:
    closing = RecordingClosing()

    ClosePositionUseCase(closing, RecordedHistory(), FakeWaitingOrdersAdapter()).execute(
        ClosePositionCommand(uuid4(), "kPEPE", ANNA)
    )

    assert closing.requests[0][1] == "kPEPE"


def test_what_the_exchange_executed_enters_the_history_with_the_asset_asked() -> None:
    executed = replace(
        OrderOutcome(uuid4(), OrderStatus.FILLED, "BTC", Decimal("0.01"), Decimal(64000), Decimal("0.3")),
        whole_position=True,
    )
    history, account_id = RecordedHistory(), uuid4()

    outcome = ClosePositionUseCase(RecordingClosing(executed), history, FakeWaitingOrdersAdapter()).execute(
        ClosePositionCommand(account_id, " BTC ", ANNA)
    )

    assert history.closings == [(account_id, "BTC", executed)]
    assert outcome == executed


def test_a_closing_refused_before_any_order_enters_no_history() -> None:
    history = RecordedHistory()

    with pytest.raises(NoOpenPositionError):
        ClosePositionUseCase(RefusingClosing(), history, FakeWaitingOrdersAdapter()).execute(
            ClosePositionCommand(uuid4(), "BTC", ANNA)
        )

    assert history.closings == []


def test_the_orders_at_limit_waiting_on_the_asset_are_cancelled_before_the_position_closes() -> None:
    """ADR-ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti."""
    events: list[str] = []
    waiting, account_id = FakeWaitingOrdersAdapter(events), uuid4()

    class Closing(RecordingClosing):
        def close(
            self,
            account_id: UUID,
            coin: str,
            user_id: UserId,
            flow_id: UUID | None,
            share: ClosingShare = WHOLE_POSITION,
        ) -> OrderOutcome:
            events.append("chiusura")
            return super().close(account_id, coin, user_id, flow_id, share)

    ClosePositionUseCase(Closing(), RecordedHistory(), waiting).execute(ClosePositionCommand(account_id, " BTC ", ANNA))

    assert waiting.asked == [("annulla", account_id, "BTC")]
    assert events == ["ordini in attesa: annulla", "chiusura"]


# R5.4.1, ADR chiusura-parziale-in-percentuale: the manual close of a part of the position.


def test_without_a_percentage_the_worker_is_asked_to_close_the_whole_position() -> None:
    closing = RecordingClosing()

    ClosePositionUseCase(closing, RecordedHistory(), FakeWaitingOrdersAdapter()).execute(
        ClosePositionCommand(uuid4(), "BTC", ANNA)
    )

    assert closing.shares == [ClosingShare(100)]


def test_the_worker_is_asked_to_close_the_percentage_of_the_position_the_user_gives() -> None:
    closing = RecordingClosing()

    ClosePositionUseCase(closing, RecordedHistory(), FakeWaitingOrdersAdapter()).execute(
        ClosePositionCommand(uuid4(), "BTC", ANNA, percent=40)
    )

    assert closing.shares == [ClosingShare(40)]


def test_a_percentage_outside_1_to_100_is_refused_before_the_worker_is_asked() -> None:
    closing, waiting = RecordingClosing(), FakeWaitingOrdersAdapter()

    with pytest.raises(ClosingPercentOutOfRangeError):
        ClosePositionUseCase(closing, RecordedHistory(), waiting).execute(
            ClosePositionCommand(uuid4(), "BTC", ANNA, percent=150)
        )

    assert (closing.requests, waiting.asked) == ([], [])


def test_a_close_of_a_part_leaves_the_position_out_of_the_history() -> None:
    executed = replace(
        OrderOutcome(uuid4(), OrderStatus.FILLED, "BTC", Decimal("0.005"), Decimal(64000), Decimal("0.3")),
        whole_position=False,
    )
    history = RecordedHistory()

    ClosePositionUseCase(RecordingClosing(executed), history, FakeWaitingOrdersAdapter()).execute(
        ClosePositionCommand(uuid4(), "BTC", ANNA, percent=50)
    )

    assert history.closings == []


def test_a_close_of_a_part_that_takes_the_whole_position_enters_the_history() -> None:
    # ADR chiusura-parziale-in-percentuale, «Chiusura che diventa totale»: the rest would be under the exchange minimum.
    executed = replace(
        OrderOutcome(uuid4(), OrderStatus.FILLED, "BTC", Decimal("0.01"), Decimal(64000), Decimal("0.3")),
        whole_position=True,
    )
    history, account_id = RecordedHistory(), uuid4()

    ClosePositionUseCase(RecordingClosing(executed), history, FakeWaitingOrdersAdapter()).execute(
        ClosePositionCommand(account_id, "BTC", ANNA, percent=95)
    )

    assert history.closings == [(account_id, "BTC", executed)]

"""What the orders of a flow do with the protections of its quota on a shared asset (R1.1.10, ADR
stop-delle-quote-sull-exchange-e-sorvegliati).
"""

from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from autotrading.application.orders.align_quota_protections import (
    AlignQuotaProtectionsCommand,
)
from autotrading.application.orders.cancel_protections import CancelProtectionsUseCase
from autotrading.application.orders.close_exchange_position import (
    CloseExchangePositionCommand,
    CloseExchangePositionUseCase,
)
from autotrading.application.orders.errors import OrderExchangeUnavailableError
from autotrading.application.orders.protect_flow_position import (
    ProtectFlowPositionCommand,
    ProtectFlowPositionUseCase,
    ProtectionOutcome,
)
from autotrading.application.orders.protect_open_positions import (
    ProtectOpenPositionsCommand,
    ProtectOpenPositionsUseCase,
)
from autotrading.application.orders.sending import RetriedCalls
from autotrading.application.orders.update_flow_protection import (
    UpdateFlowProtectionCommand,
    UpdateFlowProtectionUseCase,
)
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.flow_order import FlowOpening, FlowUpdate
from autotrading.domain.orders.order import OrderOrigin, OrderSource
from autotrading.domain.orders.protection_note import ProtectionNote
from autotrading.domain.orders.protection_request import ProtectionRequest
from autotrading.domain.orders.slippage import Slippage
from tests.fakes.pause import FakePauseAdapter
from tests.support.closings_of_exchange import ordered
from tests.support.quota_protections import ACCOUNT, ALFA, BETA, STOP, TAKE_PROFIT, Bench, level
from tests.support.retries import unlimited_retry


@pytest.fixture
def bench() -> Bench:
    return Bench()


def test_the_default_stop_of_a_quota_without_one_is_set_with_the_other_protections(bench: Bench) -> None:
    use_case = ProtectOpenPositionsUseCase(
        bench.accesses.use_case,
        bench.exchanges,
        bench.protections,
        unlimited_retry(FakePauseAdapter()),
        bench.shared,
        bench.align,
    )
    command = ProtectOpenPositionsCommand(ACCOUNT, ALFA, ("SOL",), Decimal(5))

    assert (use_case.execute(command), use_case.execute(command)) == ((), ())
    assert bench.resting() == [(STOP, Decimal(95), Decimal(6))]


def test_a_refused_default_stop_of_a_quota_is_noted(bench: Bench) -> None:
    bench.protection_exchange.rejections[STOP] = "no"
    use_case = ProtectOpenPositionsUseCase(
        bench.accesses.use_case,
        bench.exchanges,
        bench.protections,
        unlimited_retry(FakePauseAdapter()),
        bench.shared,
        bench.align,
    )

    notes = use_case.execute(ProtectOpenPositionsCommand(ACCOUNT, ALFA, ("SOL",), Decimal(5)))

    assert notes == (ProtectionNote("SOL", "stop loss non piazzato su SOL, no"),)


def test_no_default_stop_for_a_flow_without_one_or_without_a_quota(bench: Bench) -> None:
    use_case = ProtectOpenPositionsUseCase(
        bench.accesses.use_case,
        bench.exchanges,
        bench.protections,
        unlimited_retry(FakePauseAdapter()),
        bench.shared,
        bench.align,
    )

    use_case.execute(ProtectOpenPositionsCommand(ACCOUNT, ALFA, ("SOL",), Decimal(0)))
    use_case.execute(ProtectOpenPositionsCommand(ACCOUNT, uuid4(), ("SOL",), Decimal(5)))

    assert bench.recorded() == []


def update(bench: Bench, flow_id: UUID, stop: int | None, target: int | None, *, remove: bool = False) -> list[str]:
    protection = ProtectionRequest(
        None if stop is None else Decimal(stop), None if target is None else Decimal(target), Decimal(0), None
    )
    command = UpdateFlowProtectionCommand(
        bench.access,
        ACCOUNT,
        flow_id,
        FlowUpdate("SOL", protection, remove_target=remove),
        RetriedCalls(unlimited_retry(FakePauseAdapter())),
    )
    use_case = UpdateFlowProtectionUseCase(bench.exchanges, bench.protections, bench.shared, bench.align)
    return [note.text for note in use_case.execute(command)]


def test_an_update_moves_the_level_of_the_quota_of_the_flow_alone(bench: Bench) -> None:
    bench.aligned(level(ALFA, 80), level(BETA, 130))

    notes = update(bench, BETA, 125, 70)

    assert notes == ["stop SOL da 130 a 125", "obiettivo SOL da nessuno a 70"]
    assert bench.resting() == [(STOP, Decimal(80), Decimal(6))]
    assert update(bench, BETA, 125, None, remove=True) == ["obiettivo SOL da 70 a nessuno"]
    assert bench.recorded() == sorted([(ALFA, STOP, Decimal(80), Decimal(6)), (BETA, STOP, Decimal(125), None)])


def test_an_update_the_exchange_refuses_is_noted_and_changes_nothing(bench: Bench) -> None:
    bench.aligned(level(ALFA, 80))
    bench.protection_exchange.rejections[STOP] = "no"

    assert update(bench, ALFA, 90, None) == ["stop SOL non aggiornato, no"]
    assert bench.recorded() == [(ALFA, STOP, Decimal(80), Decimal(6))]


def protect(bench: Bench, stop: int | None, target: int | None) -> ProtectionOutcome:
    """The opening of alfa just executed at 100 on the shared asset, protected with the levels of the agent."""
    request = ProtectionRequest(
        None if stop is None else Decimal(stop), None if target is None else Decimal(target), Decimal(0), None
    )
    command = ProtectFlowPositionCommand(
        bench.access,
        ACCOUNT,
        ALFA,
        OrderSource(OrderOrigin.FLOW, "cycle"),
        FlowOpening("SOL", Direction.LONG, Decimal(1000), 2, request),
        Decimal(100),
        bench.exchange.markets["SOL"],
        RetriedCalls(unlimited_retry(FakePauseAdapter())),
    )
    use_case = ProtectFlowPositionUseCase(
        bench.exchanges, bench.protections, bench.orders, Slippage.default(), bench.shared, bench.align
    )
    return use_case.execute(command)


def test_an_opening_on_a_shared_asset_sets_the_levels_of_the_quota_of_the_flow(bench: Bench) -> None:
    outcome = protect(bench, 80, 150)

    assert (outcome.closing, outcome.notes) == (None, ())
    assert bench.resting() == [(STOP, Decimal(80), Decimal(6)), (TAKE_PROFIT, Decimal(150), Decimal(6))]


def test_a_stop_of_a_quota_the_exchange_refuses_closes_the_quota(bench: Bench) -> None:
    bench.protection_exchange.rejections[STOP] = "no"

    outcome = protect(bench, 80, None)

    assert outcome.closing is not None
    assert outcome.closing.request.market_order.size == Decimal(10)
    assert [note.text for note in outcome.notes] == ["posizione SOL chiusa: stop loss non piazzato, no"]


def test_a_take_profit_of_a_quota_the_exchange_refuses_leaves_the_quota_open(bench: Bench) -> None:
    bench.protection_exchange.rejections[TAKE_PROFIT] = "no"

    outcome = protect(bench, 80, 150)

    assert outcome.closing is None
    assert [note.text for note in outcome.notes] == ["take profit non piazzato su SOL, no"]


class _FailingAlignment:
    def execute(self, _command: AlignQuotaProtectionsCommand) -> None:
        raise OrderExchangeUnavailableError


def test_a_closing_done_is_not_undone_by_protections_that_cannot_be_set(
    bench: Bench, caplog: pytest.LogCaptureFixture
) -> None:
    close = CloseExchangePositionUseCase(
        bench.accesses.use_case,
        bench.exchanges,
        bench.orders,
        Slippage.default(),
        CancelProtectionsUseCase(bench.accesses.use_case, bench.exchanges, bench.protections),
        bench.shared,
        _FailingAlignment(),  # type: ignore[arg-type]  # only execute is called
        unlimited_retry(FakePauseAdapter()),
    )
    source = OrderSource(OrderOrigin.MANUAL, "oid-anna", closing_flow_id=ALFA)

    closing = ordered(close.execute(CloseExchangePositionCommand(ACCOUNT, "SOL", source)))

    assert closing.order.execution is not None
    assert "protezioni delle quote lasciate al controllo successivo" in caplog.text


def test_a_quota_with_its_stop_keeps_it_and_takes_no_default_one(bench: Bench) -> None:
    bench.aligned(level(ALFA, 80))
    use_case = ProtectOpenPositionsUseCase(
        bench.accesses.use_case,
        bench.exchanges,
        bench.protections,
        unlimited_retry(FakePauseAdapter()),
        bench.shared,
        bench.align,
    )

    use_case.execute(ProtectOpenPositionsCommand(ACCOUNT, ALFA, ("SOL",), Decimal(5)))

    assert bench.resting() == [(STOP, Decimal(80), Decimal(6))]

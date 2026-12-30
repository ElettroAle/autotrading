"""The periodic check of the accounts whose flows hold open positions (Bug 778, ADR
riconciliazione-periodica-dei-conti-con-posizioni-aperte)."""

import logging
from datetime import timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from autotrading.domain.flows.account_activity import AccountActivity
from autotrading.domain.flows.equity_reading import EquityReading
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.statistics_period import TimeWindow
from tests.support.account_reconciliations import ACCOUNT, INTERVAL, OTHER_ACCOUNT, WARNING, Bench
from tests.support.activity import READ_AT, a_fill, an_activity


@pytest.fixture
def bench() -> Bench:
    return Bench()


def test_an_account_with_open_positions_is_reconciled_once_its_interval_has_passed(bench: Bench) -> None:
    account_id = bench.read_with(bench.flow("BTC"), "BTC").account_id

    bench.check()

    assert bench.activity.read == [account_id]
    reading = bench.readings.last_reading(ACCOUNT)
    assert reading is not None
    assert reading.read_at == READ_AT


def test_the_new_cases_are_told_as_in_the_cycle(bench: Bench) -> None:
    bench.read_with(bench.flow("BTC"), "BTC")

    bench.check()

    assert bench.notices.told == [()]


def test_an_account_whose_interval_has_not_passed_is_not_read(bench: Bench) -> None:
    flow = bench.flow("BTC")
    bench.read_with(flow, "BTC")
    bench.intervals.intervals[ACCOUNT] = timedelta(minutes=15)

    bench.check()

    assert bench.activity.read == []


def test_an_account_without_open_positions_is_not_read(bench: Bench) -> None:
    bench.read_with(bench.flow("BTC"))

    bench.check()

    assert bench.activity.read == []


def test_an_account_never_read_is_left_to_the_cycle(bench: Bench) -> None:
    bench.flow("BTC")

    bench.check()

    assert bench.activity.read == []


def test_a_draft_takes_no_account(bench: Bench) -> None:
    bench.read_with(bench.flow("BTC", account_id=OTHER_ACCOUNT, status=FlowStatus.DRAFT), "BTC")

    bench.check()

    assert bench.activity.read == []
    assert bench.waiting.asked == []


def test_the_account_of_an_archived_flow_is_read_while_its_last_reading_had_open_positions(bench: Bench) -> None:
    """ADR conto-riletto-e-stato-dopo-lo-stop-e-l-archiviazione-del-flusso."""
    flow, order = bench.flow("BTC", status=FlowStatus.ARCHIVED), uuid4()
    bench.read_with(flow, "BTC")
    bench.ledger.expect(flow.id, "BTC", Decimal(1))
    bench.orders.add(order, ACCOUNT, flow.id)
    closing = a_fill("BTC", order, realized_pnl=Decimal("28.75"), size=Decimal(-1), start_position=Decimal(1))
    bench.activity.executions[ACCOUNT] = [closing]

    bench.check()

    assert bench.activity.read == [ACCOUNT]
    totals = bench.ledger.totals[flow.id]
    assert (totals.realized_pnl, totals.expected("BTC")) == (Decimal("28.75"), Decimal(0))


def test_the_account_of_an_archived_flow_is_read_once_after_its_last_closing(bench: Bench) -> None:
    """ADR conto-riletto-e-stato-dopo-lo-stop-e-l-archiviazione-del-flusso."""
    bench.read_with(bench.flow("BTC", status=FlowStatus.ARCHIVED), "BTC")
    bench.check()
    bench.clock.current += INTERVAL

    bench.check()

    assert bench.activity.read == [ACCOUNT]


def test_the_account_of_an_archived_flow_without_open_positions_at_its_last_reading_is_not_read(bench: Bench) -> None:
    """ADR conto-riletto-e-stato-dopo-lo-stop-e-l-archiviazione-del-flusso."""
    bench.read_with(bench.flow("BTC", status=FlowStatus.ARCHIVED))

    bench.check()

    assert bench.activity.read == []


def test_an_archived_flow_and_the_flow_in_use_of_its_account_are_reconciled_together(bench: Bench) -> None:
    archived = bench.flow("BTC", status=FlowStatus.ARCHIVED)
    bench.flow("ETH")
    bench.read_with(archived, "BTC")

    bench.check()

    assert bench.activity.read == [ACCOUNT]


def test_a_removed_account_left_with_archived_flows_alone_is_passed_over_in_silence(
    bench: Bench, caplog: pytest.LogCaptureFixture
) -> None:
    removed = bench.flow("BTC", account_id=uuid4(), status=FlowStatus.ARCHIVED)
    bench.read_with(removed, "BTC")

    with caplog.at_level(logging.WARNING, logger="autotrading.flows"):
        bench.check()

    assert bench.activity.read == []
    assert WARNING not in caplog.messages


def test_an_account_with_another_reconciliation_running_is_left_to_it(bench: Bench) -> None:
    flow = bench.flow("BTC")
    before = bench.read_with(flow, "BTC")

    with bench.lock.try_hold(ACCOUNT) as running:
        assert running
        bench.check()

    assert bench.activity.read == []
    assert bench.readings.last_reading(ACCOUNT) == before
    with bench.lock.try_hold(ACCOUNT) as free:
        assert free


def test_the_account_is_held_while_it_is_reconciled_and_its_flows_are_left_free(bench: Bench) -> None:
    alfa, beta = bench.flow("BTC"), bench.flow("ETH")
    bench.read_with(alfa, "BTC")
    held: list[bool] = []

    def reading_under_the_lock(_: UUID) -> AccountActivity:
        with bench.lock.try_hold(ACCOUNT) as free:
            held.append(not free)
        for flow in (alfa, beta):
            with bench.cycles.hold(flow.id.value) as free:
                held.append(not free)
        return an_activity()

    bench.activity.unread = reading_under_the_lock

    bench.check()

    assert held == [True, False, False]
    with bench.lock.try_hold(ACCOUNT) as free:
        assert free


def test_an_exchange_that_does_not_answer_leaves_the_account_for_the_next_check(
    bench: Bench, caplog: pytest.LogCaptureFixture
) -> None:
    flow = bench.flow("BTC")
    before = bench.read_with(flow, "BTC")
    bench.activity.reachable = False

    with caplog.at_level(logging.WARNING, logger="autotrading.flows"):
        bench.check()

    assert bench.readings.last_reading(ACCOUNT) == before
    assert bench.store.flows == [flow]
    assert WARNING in caplog.messages


def test_an_error_on_one_account_leaves_the_others_going(bench: Bench, caplog: pytest.LogCaptureFixture) -> None:
    unknown = bench.flow("BTC", account_id=uuid4())
    bench.read_with(unknown, "BTC")
    bench.read_with(bench.flow("ETH", account_id=OTHER_ACCOUNT), "ETH")

    with caplog.at_level(logging.WARNING, logger="autotrading.flows"):
        bench.check()

    assert bench.activity.read == [OTHER_ACCOUNT]
    [record] = [record for record in caplog.records if record.message == WARNING]
    assert record.__dict__["account_id"] == str(unknown.assigned_account_id)


def test_the_orders_waiting_on_an_account_are_followed_before_it_is_reconciled(bench: Bench) -> None:
    """ADR-ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti."""
    bench.read_with(bench.flow("BTC"), "BTC")

    bench.check()

    assert bench.waiting.asked == [("segui", ACCOUNT, None)]
    assert bench.activity.read == [ACCOUNT]


def test_an_account_with_orders_waiting_is_due_at_every_check_whatever_its_interval(bench: Bench) -> None:
    bench.read_with(bench.flow("BTC"))
    bench.intervals.intervals[ACCOUNT] = timedelta(minutes=15)
    bench.waiting.with_orders.add(ACCOUNT)

    bench.check()

    assert bench.activity.read == [ACCOUNT]


def test_an_account_never_read_with_orders_waiting_is_reconciled_all_the_same(bench: Bench) -> None:
    bench.flow("BTC")
    bench.waiting.with_orders.add(ACCOUNT)

    bench.check()

    assert bench.activity.read == [ACCOUNT]


def test_the_account_is_free_while_its_waiting_orders_are_followed(bench: Bench) -> None:
    """Who follows the orders holds the account on its own: the check holds it only for the reconciliation."""
    bench.read_with(bench.flow("BTC"), "BTC")
    free: list[bool] = []

    def follow(account_id: UUID) -> bool:
        with bench.lock.try_hold(account_id) as held:
            free.append(held)
        return False

    bench.waiting.execute = follow  # type: ignore[method-assign]  # the fake observes the lock at the call

    bench.check()

    assert free == [True]


def test_the_check_records_the_value_of_every_flow_from_the_reading_it_made(bench: Bench) -> None:
    flow = bench.flow("BTC")
    bench.read_with(flow, "BTC")

    bench.check()

    [value] = bench.equity.of_flow(flow.id.value, TimeWindow())
    assert value == EquityReading(flow.id.value, READ_AT, flow.configuration.assigned_capital)
    assert bench.activity.read == [ACCOUNT]


def test_an_account_not_read_gets_no_value(bench: Bench) -> None:
    flow = bench.flow("BTC")
    bench.read_with(flow, "BTC", ago=timedelta(seconds=1))

    bench.check()

    assert bench.equity.of_flow(flow.id.value, TimeWindow()) == []


def test_a_value_that_cannot_be_written_stops_neither_the_reconciliation_nor_the_other_accounts(
    bench: Bench, caplog: pytest.LogCaptureFixture
) -> None:
    bench.values.failing = True
    first = bench.flow("BTC")
    second = bench.flow("ETH", account_id=OTHER_ACCOUNT)
    bench.read_with(first, "BTC")
    bench.read_with(second, "ETH")

    with caplog.at_level(logging.WARNING, logger="autotrading.flows"):
        bench.check()

    assert bench.activity.read == [ACCOUNT, OTHER_ACCOUNT]
    for flow in (first, second):
        reading = bench.readings.last_reading(flow.assigned_account_id)
        assert reading is not None
        assert reading.read_at == READ_AT
    assert [record.message for record in caplog.records] == ["valore dei flussi non registrato"] * 2

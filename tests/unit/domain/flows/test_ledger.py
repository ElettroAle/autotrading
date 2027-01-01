from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from autotrading.domain.flows.asset_quota import AssetQuota, QuotaBook
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.ledger import (
    AccountLedger,
    BalanceMovement,
    Execution,
    ExecutionKind,
    ExecutionsWindow,
    FlowTotals,
    FundingEntry,
    FundingPayment,
    LedgerEntry,
    LedgerKeys,
    OffsetClosing,
    PlatformOrder,
    PlatformOrders,
)
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.support.activity import READ_AT, a_fill, a_movement, a_payment
from tests.support.flows import a_configuration, a_flow

TENANT = TenantId(uuid4())
ACCOUNT = uuid4()
EARLIER = READ_AT - timedelta(minutes=10)


def flow_on(*assets: str, status: FlowStatus = FlowStatus.ACTIVE) -> Flow:
    return a_flow(TENANT, account_id=ACCOUNT, status=status, configuration=a_configuration(assets=assets))


def holding(flow: Flow, asset: str, size: Decimal) -> dict[FlowId, FlowTotals]:
    return {flow.id: FlowTotals(flow.id, positions=frozendict({asset: size}))}


def attributed(
    flows: list[Flow],
    window: ExecutionsWindow,
    orders: PlatformOrders | None = None,
    totals: dict[FlowId, FlowTotals] | None = None,
) -> AccountLedger:
    return AccountLedger.attributed(flows, window, orders or {}, totals or {})


def window_of(
    *executions: Execution, funding: tuple[FundingPayment, ...] = (), movements: tuple[BalanceMovement, ...] = ()
) -> ExecutionsWindow:
    return ExecutionsWindow(executions, funding, complete=True, movements=movements)


def test_an_execution_of_an_order_of_the_flow_belongs_to_the_flow() -> None:
    flow, order = flow_on("BTC"), uuid4()

    (entry,) = attributed([flow], window_of(a_fill("BTC", order)), {order: PlatformOrder(flow.id)}).entries

    assert (entry.flow_id, entry.kind, entry.platform_order) == (flow.id, ExecutionKind.FLOW_ORDER, True)


def test_an_order_of_the_platform_sent_for_no_flow_belongs_to_the_flow_that_owns_the_asset() -> None:
    flow, manual = flow_on("BTC"), uuid4()

    (entry,) = attributed([flow], window_of(a_fill("BTC", manual)), {manual: PlatformOrder(None)}).entries

    assert (entry.flow_id, entry.kind, entry.platform_order) == (flow.id, ExecutionKind.FLOW_ORDER, True)


def test_an_order_of_the_verification_procedure_belongs_to_no_flow_even_on_an_asset_of_a_flow() -> None:
    flow, check = flow_on("BTC"), uuid4()

    (entry,) = attributed(
        [flow], window_of(a_fill("BTC", check)), {check: PlatformOrder(None, verification=True)}
    ).entries

    assert (entry.flow_id, entry.kind, entry.platform_order) == (None, ExecutionKind.UNATTRIBUTED, True)


def test_an_order_of_the_platform_for_no_flow_on_an_asset_of_no_flow_belongs_to_no_flow() -> None:
    manual = uuid4()

    (entry,) = attributed([flow_on("BTC")], window_of(a_fill("SOL", manual)), {manual: PlatformOrder(None)}).entries

    assert (entry.flow_id, entry.kind, entry.platform_order) == (None, ExecutionKind.UNATTRIBUTED, True)


def test_a_liquidation_without_an_order_of_the_platform_belongs_to_the_flow_of_the_asset() -> None:
    flow = flow_on("BTC")

    (entry,) = attributed([flow], window_of(a_fill("BTC", None, liquidation=True))).entries

    assert (entry.flow_id, entry.kind, entry.platform_order) == (flow.id, ExecutionKind.LIQUIDATION, False)


def test_a_closing_of_exactly_the_position_of_the_flow_belongs_to_the_flow() -> None:
    flow = flow_on("BTC")
    closing = a_fill("BTC", None, size=Decimal(-2), start_position=Decimal(2))

    (entry,) = attributed([flow], window_of(closing), totals=holding(flow, "BTC", Decimal(2))).entries

    assert (entry.flow_id, entry.kind) == (flow.id, ExecutionKind.OUTSIDE_CLOSING)


def test_a_partial_closing_outside_belongs_to_no_flow() -> None:
    flow = flow_on("BTC")
    partial = a_fill("BTC", None, size=Decimal(-1), start_position=Decimal(2))

    (entry,) = attributed([flow], window_of(partial), totals=holding(flow, "BTC", Decimal(2))).entries

    assert (entry.flow_id, entry.kind) == (None, ExecutionKind.UNATTRIBUTED)


def test_a_closing_of_a_position_bigger_than_the_one_of_the_flow_belongs_to_no_flow() -> None:
    flow = flow_on("BTC")
    bigger = a_fill("BTC", None, size=Decimal(-3), start_position=Decimal(3))

    (entry,) = attributed([flow], window_of(bigger), totals=holding(flow, "BTC", Decimal(2))).entries

    assert entry.flow_id is None


def test_an_execution_outside_with_no_position_of_the_flow_belongs_to_no_flow() -> None:
    flow = flow_on("BTC")

    (entry,) = attributed([flow], window_of(a_fill("BTC", None, size=Decimal(0)))).entries

    assert (entry.flow_id, entry.kind) == (None, ExecutionKind.UNATTRIBUTED)


def test_an_execution_on_an_asset_of_no_flow_belongs_to_no_flow() -> None:
    (entry,) = attributed([flow_on("BTC")], window_of(a_fill("SOL", None, liquidation=True))).entries

    assert (entry.flow_id, entry.kind) == (None, ExecutionKind.UNATTRIBUTED)


def test_an_archived_flow_owns_no_asset() -> None:
    flow, manual = flow_on("BTC", status=FlowStatus.ARCHIVED), uuid4()

    (entry,) = attributed([flow], window_of(a_fill("BTC", manual)), {manual: PlatformOrder(None)}).entries

    assert entry.flow_id is None


def test_the_position_opened_by_the_flow_in_the_same_window_is_the_one_its_closing_matches() -> None:
    flow, order = flow_on("BTC"), uuid4()
    opening = a_fill("BTC", order, fill_id="1", size=Decimal(2), executed_at=EARLIER)
    closing = a_fill("BTC", None, fill_id="2", size=Decimal(-2), start_position=Decimal(2))

    ledger = attributed([flow], window_of(closing, opening), {order: PlatformOrder(flow.id)})

    assert [(entry.execution.fill_id, entry.kind) for entry in ledger.entries] == [
        ("1", ExecutionKind.FLOW_ORDER),
        ("2", ExecutionKind.OUTSIDE_CLOSING),
    ]


def test_funding_belongs_to_the_flow_holding_a_position_on_the_asset() -> None:
    flow = flow_on("BTC")
    payment = a_payment("BTC", Decimal("-0.3"))

    ledger = attributed([flow], window_of(funding=(payment,)), totals=holding(flow, "BTC", Decimal(1)))

    assert ledger.funding == (FundingEntry(payment, flow.id),)


def test_funding_of_a_position_no_flow_holds_belongs_to_no_flow() -> None:
    payments = (a_payment("BTC", Decimal(1)), a_payment("SOL", Decimal(1)))

    ledger = attributed([flow_on("BTC")], window_of(funding=payments))

    assert [entry.flow_id for entry in ledger.funding] == [None, None]


def test_funding_paid_after_the_flow_closed_belongs_to_no_flow() -> None:
    flow, order = flow_on("BTC"), uuid4()
    closing = a_fill("BTC", order, size=Decimal(-1), executed_at=EARLIER)

    ledger = attributed(
        [flow],
        window_of(closing, funding=(a_payment("BTC", Decimal(1)),)),
        {order: PlatformOrder(flow.id)},
        holding(flow, "BTC", Decimal(1)),
    )

    assert [entry.flow_id for entry in ledger.funding] == [None]


def test_the_latest_moment_is_that_of_the_newest_execution_or_payment() -> None:
    flow = flow_on("BTC")
    window = window_of(a_fill("BTC", None, executed_at=EARLIER), funding=(a_payment("BTC", Decimal(1)),))

    assert attributed([flow], window).latest == READ_AT
    assert attributed([flow], window_of()).latest is None


def test_the_totals_add_realized_pnl_fees_funding_and_the_signed_size() -> None:
    flow = flow_on("BTC")
    totals = (
        FlowTotals(flow.id)
        .with_execution(_entry(a_fill("BTC", None, size=Decimal(2), realized_pnl=Decimal(5), fee=Decimal(1))))
        .with_execution(_entry(a_fill("BTC", None, size=Decimal(-1), realized_pnl=Decimal(-2), fee=Decimal(1))))
        .with_funding(a_payment("BTC", Decimal("-0.5")))
    )

    assert (totals.realized_pnl, totals.fees, totals.funding) == (Decimal(3), Decimal(2), Decimal("-0.5"))
    assert (totals.expected("BTC"), totals.expected("ETH")) == (Decimal(1), Decimal(0))


def test_the_keys_already_recorded_leave_only_the_unknown_part_of_the_window() -> None:
    known, new = a_fill("BTC", None, fill_id="1"), a_fill("BTC", None, fill_id="2")
    paid, unpaid = a_payment("BTC", Decimal(1), paid_at=EARLIER), a_payment("BTC", Decimal(1))
    keys = LedgerKeys(frozenset({known.key}), frozenset({paid.key}))

    unknown = keys.unknown_in(window_of(known, new, funding=(paid, unpaid)))

    assert (unknown.executions, unknown.funding) == ((new,), (unpaid,))


def test_the_movements_already_recorded_leave_only_the_unknown_ones() -> None:
    known, new = a_movement(Decimal(200), movement_id="0x1"), a_movement(Decimal(-50), movement_id="0x2")
    keys = LedgerKeys(movements=frozenset({known.key}))

    assert keys.unknown_in(window_of(movements=(known, new))).movements == (new,)


def test_a_movement_is_known_by_its_identifier_and_its_moment() -> None:
    first = a_movement(Decimal(200), movement_id="0x0", moved_at=EARLIER)
    second = a_movement(Decimal(100), movement_id="0x0")

    assert first.key != second.key


def test_the_movements_of_the_window_enter_the_ledger_as_they_are() -> None:
    movements = (a_movement(Decimal(200), movement_id="0x1"), a_movement(Decimal(-50), movement_id="0x2"))

    assert attributed([flow_on("BTC")], window_of(movements=movements)).movements == movements


def test_the_latest_moment_counts_the_movements() -> None:
    window = window_of(a_fill("BTC", None, executed_at=EARLIER), movements=(a_movement(Decimal(1)),))

    assert attributed([flow_on("BTC")], window).latest == READ_AT


def test_a_closing_of_the_size_of_the_flow_out_of_a_bigger_position_belongs_to_no_flow() -> None:
    flow = flow_on("BTC")
    out_of_more = a_fill("BTC", None, size=Decimal(-2), start_position=Decimal(3))

    (entry,) = attributed([flow], window_of(out_of_more), totals=holding(flow, "BTC", Decimal(2))).entries

    assert entry.flow_id is None


def _entry(execution: Execution) -> LedgerEntry:
    return LedgerEntry(execution, None, ExecutionKind.FLOW_ORDER)


def shared_quotas(alfa: str = "10", beta: str = "5") -> tuple[Flow, Flow, tuple[AssetQuota, ...]]:
    """Alfa and beta with a quota each on SOL, entered at 100."""
    first, second = flow_on("SOL"), flow_on("SOL")
    quotas = tuple(
        AssetQuota(flow.id, "SOL", Decimal(size), Decimal(100), 1) for flow, size in ((first, alfa), (second, beta))
    )
    return first, second, quotas


def divided(
    alfa: Flow,
    beta: Flow,
    quotas: tuple[AssetQuota, ...],
    execution: Execution,
    sent: PlatformOrder | None = None,
) -> list[tuple[FlowId | None, ExecutionKind, Decimal, Decimal, Decimal]]:
    orders = {} if sent is None or execution.order_id is None else {execution.order_id: sent}
    book = QuotaBook(frozenset({"SOL"}), quotas)
    ledger = AccountLedger.attributed([alfa, beta], window_of(execution), orders, {}, book)
    return [
        (entry.flow_id, entry.kind, entry.execution.size, entry.execution.fee, entry.flow_pnl)
        for entry in ledger.entries
    ]


def closing_of(size: str, order: UUID | None = None, *, liquidation: bool = False) -> Execution:
    return replace(
        a_fill("SOL", order, size=Decimal(size)),
        price=Decimal(80),
        fee=Decimal(3),
        start_position=-Decimal(size),
        liquidation=liquidation,
    )


def test_the_closing_of_the_account_closes_every_quota_at_its_one_price() -> None:
    alfa, beta, quotas = shared_quotas()
    order = uuid4()

    entries = divided(alfa, beta, quotas, closing_of("-15", order), PlatformOrder(None))

    assert entries == [
        (alfa.id, ExecutionKind.ACCOUNT_CLOSING, Decimal(-10), Decimal(2), Decimal(-200)),
        (beta.id, ExecutionKind.ACCOUNT_CLOSING, Decimal(-5), Decimal(1), Decimal(-100)),
    ]


@pytest.mark.parametrize("sent", [PlatformOrder(None, verification=True), None])
def test_an_order_of_the_verification_or_a_part_closed_outside_takes_no_quota(sent: PlatformOrder | None) -> None:
    alfa, beta, quotas = shared_quotas()
    order = uuid4() if sent else None

    entries = divided(alfa, beta, quotas, closing_of("-7", order), sent)

    assert [kind for _, kind, *_ in entries] == [ExecutionKind.UNATTRIBUTED]


def test_the_whole_position_closed_outside_closes_every_quota() -> None:
    alfa, beta, quotas = shared_quotas()

    entries = divided(alfa, beta, quotas, closing_of("-15"))

    assert [(flow, kind, size) for flow, kind, size, *_ in entries] == [
        (alfa.id, ExecutionKind.OUTSIDE_CLOSING, Decimal(-10)),
        (beta.id, ExecutionKind.OUTSIDE_CLOSING, Decimal(-5)),
    ]


def test_a_liquidation_closes_every_quota_and_charges_those_in_the_direction_of_the_position() -> None:
    alfa, beta, quotas = shared_quotas("10", "-4")

    entries = divided(alfa, beta, quotas, closing_of("-6", liquidation=True))

    assert entries == [
        (alfa.id, ExecutionKind.LIQUIDATION, Decimal(-10), Decimal(3), Decimal(-200)),
        (beta.id, ExecutionKind.LIQUIDATION, Decimal(4), Decimal(0), Decimal(80)),
    ]


def test_quotas_that_cancel_each_other_out_close_in_the_ledger_without_an_order() -> None:
    alfa, beta, quotas = shared_quotas("10", "-10")
    order = uuid4()
    closing = OffsetClosing("SOL", Decimal("0.5"), Decimal(120), order, READ_AT)

    ledger = AccountLedger.offsetting(QuotaBook(frozenset({"SOL"}), quotas), closing, quotas)

    assert [
        (entry.flow_id, entry.kind, entry.execution.size, entry.execution.price, entry.flow_pnl, entry.share)
        for entry in ledger.entries
    ] == [
        (alfa.id, ExecutionKind.ACCOUNT_CLOSING, Decimal(-5), Decimal(120), Decimal(100), True),
        (beta.id, ExecutionKind.ACCOUNT_CLOSING, Decimal(5), Decimal(120), Decimal(-100), True),
    ]
    assert {entry.execution.order_id for entry in ledger.entries} == {order}
    assert [quota.size for quota in ledger.quotas.after] == [Decimal(5), Decimal(-5)]
    assert ledger.quotas.before == quotas


def test_two_recordings_one_after_the_other_add_up() -> None:
    first = AccountLedger((LedgerEntry(a_fill("SOL", None), None, ExecutionKind.UNATTRIBUTED),), ())
    second = AccountLedger(
        (LedgerEntry(a_fill("BTC", None), None, ExecutionKind.UNATTRIBUTED),),
        (FundingEntry(a_payment("BTC", Decimal(1)), None),),
        (a_movement(Decimal(1)),),
    )

    both = first.followed_by(second)

    assert (both.entries, both.funding, both.movements) == (
        first.entries + second.entries,
        second.funding,
        second.movements,
    )

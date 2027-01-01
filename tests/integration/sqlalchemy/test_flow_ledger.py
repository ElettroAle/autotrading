from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Engine, bindparam, func, select, text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from autotrading.adapters.outbound.sqlalchemy.account_repository import SqlAlchemyAccountRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.flow_ledger import SqlAlchemyFlowLedgerAdapter
from autotrading.adapters.outbound.sqlalchemy.flow_repository import SqlAlchemyFlowRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.tenant_repository import SqlAlchemyTenantRepositoryAdapter
from autotrading.application.flows.errors import FlowQuotaConflictError
from autotrading.domain.accounts.sealed_credentials import SealedCredentials
from autotrading.domain.flows.asset_quota import AssetQuota
from autotrading.domain.flows.closed_position import CloseReason
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.ledger import (
    AccountLedger,
    BalanceMovement,
    Execution,
    ExecutionKind,
    FlowTotals,
    FundingEntry,
    FundingPayment,
    LedgerEntry,
    LedgerKeys,
    QuotaChange,
)
from autotrading.domain.tenancy.tenant import Tenant
from autotrading.domain.tenancy.tenant_id import TenantId
from autotrading.domain.tenancy.user_id import UserId
from tests.support.accounts import an_account
from tests.support.flows import a_flow

pytestmark = pytest.mark.integration

READ_AT = datetime(2026, 11, 12, 10, 0, tzinfo=UTC)
EARLIER = READ_AT - timedelta(minutes=10)


def new_account(database: Engine) -> tuple[TenantId, UUID]:
    tenant = Tenant.found_for(UserId(f"oid-{uuid4()}"))
    SqlAlchemyTenantRepositoryAdapter(database).add(tenant)
    account = an_account(tenant.id, f"conto-{uuid4()}", SealedCredentials(1, b"\x00sealed"))
    SqlAlchemyAccountRepositoryAdapter(database, tenant.id).add(account)
    return tenant.id, account.id.value


def an_execution(
    fill_id: str,
    *,
    size: Decimal = Decimal(1),
    realized_pnl: Decimal = Decimal(0),
    fee: Decimal = Decimal(0),
    executed_at: datetime = READ_AT,
    asset: str = "BTC",
) -> Execution:
    return Execution(
        fill_id, f"o-{fill_id}", uuid4(), asset, size, Decimal(100), fee, realized_pnl, Decimal(0), False, executed_at
    )


def of_flow(flow_id: FlowId | None, *executions: Execution, funding: tuple[FundingEntry, ...] = ()) -> AccountLedger:
    kind = ExecutionKind.UNATTRIBUTED if flow_id is None else ExecutionKind.FLOW_ORDER
    return AccountLedger(tuple(LedgerEntry(execution, flow_id, kind, True) for execution in executions), funding)


def test_the_executions_enter_the_ledger_and_the_totals_of_their_flow(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    flow_id, ledger = FlowId.new(), SqlAlchemyFlowLedgerAdapter(database, tenant_id)
    payment = FundingEntry(FundingPayment("BTC", Decimal("-0.5"), READ_AT), flow_id)
    recorded = of_flow(
        flow_id,
        an_execution("1", size=Decimal(2), realized_pnl=Decimal(5), fee=Decimal(1), executed_at=EARLIER),
        an_execution("2", size=Decimal("-0.5"), realized_pnl=Decimal(-2), fee=Decimal("0.5"), asset="ETH"),
        funding=(payment,),
    )

    added = ledger.record(account_id, recorded, READ_AT)

    assert added == recorded
    assert ledger.totals_of([flow_id]) == {
        flow_id: FlowTotals(
            flow_id, Decimal(3), Decimal("1.5"), Decimal("-0.5"), {"BTC": Decimal(2), "ETH": Decimal("-0.5")}
        )
    }
    assert ledger.cursor(account_id) == READ_AT


def test_an_execution_recorded_twice_is_counted_once(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    flow_id, ledger = FlowId.new(), SqlAlchemyFlowLedgerAdapter(database, tenant_id)
    payment = FundingEntry(FundingPayment("BTC", Decimal(1), READ_AT), flow_id)
    recorded = of_flow(flow_id, an_execution("1", realized_pnl=Decimal(5)), funding=(payment,))
    ledger.record(account_id, recorded, READ_AT)

    again = ledger.record(account_id, recorded, READ_AT)

    assert (again.entries, again.funding) == ((), ())
    totals = ledger.totals_of([flow_id])[flow_id]
    assert (totals.realized_pnl, totals.funding, totals.expected("BTC")) == (Decimal(5), Decimal(1), Decimal(1))


def test_the_totals_equal_the_sums_of_the_whole_ledger(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    flow_id, ledger = FlowId.new(), SqlAlchemyFlowLedgerAdapter(database, tenant_id)
    for index in range(5):
        payment = FundingEntry(FundingPayment("BTC", Decimal("0.1"), READ_AT + timedelta(hours=index)), flow_id)
        execution = an_execution(str(index), realized_pnl=Decimal(index), fee=Decimal("0.2"), size=Decimal(-1) ** index)
        ledger.record(account_id, of_flow(flow_id, execution, funding=(payment,)), READ_AT)

    assert ledger.recomputed_totals(flow_id) == ledger.totals_of([flow_id])[flow_id]


def test_a_flow_without_any_execution_has_no_totals(database: Engine) -> None:
    tenant_id, _ = new_account(database)

    assert SqlAlchemyFlowLedgerAdapter(database, tenant_id).totals_of([FlowId.new()]) == {}


def test_an_execution_of_no_flow_is_recorded_without_totals(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    ledger = SqlAlchemyFlowLedgerAdapter(database, tenant_id)

    added = ledger.record(account_id, of_flow(None, an_execution("1")), READ_AT)

    assert len(added.entries) == 1
    assert ledger.recorded_since(account_id, EARLIER).executions == frozenset({("1", "o-1")})


def test_the_keys_recorded_since_a_moment_are_only_the_newer_ones(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    ledger = SqlAlchemyFlowLedgerAdapter(database, tenant_id)
    old = FundingEntry(FundingPayment("BTC", Decimal(1), EARLIER), None)
    new = FundingEntry(FundingPayment("BTC", Decimal(1), READ_AT), None)
    recorded = of_flow(None, an_execution("1", executed_at=EARLIER), an_execution("2"), funding=(old, new))
    ledger.record(account_id, recorded, READ_AT)

    keys = ledger.recorded_since(account_id, READ_AT)

    assert (keys.executions, keys.funding) == (frozenset({("2", "o-2")}), frozenset({("BTC", READ_AT)}))


# ADR saldo-atteso-dalle-righe-del-registro-dopo-la-lettura-precedente: the rows after a reading, whoever recorded them.
def test_the_rows_recorded_after_a_moment_are_read_back_oldest_first(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    ledger = SqlAlchemyFlowLedgerAdapter(database, tenant_id)
    flow_id = FlowId.new()
    later = READ_AT + timedelta(minutes=1)
    funding = (
        FundingEntry(FundingPayment("BTC", Decimal(1), EARLIER), flow_id),
        FundingEntry(FundingPayment("BTC", Decimal("-0.5"), READ_AT), flow_id),
        FundingEntry(FundingPayment("ETH", Decimal(2), later), None),
    )
    closing = an_execution("2", realized_pnl=Decimal("4.6"), fee=Decimal("0.1"), executed_at=later)
    recorded = of_flow(flow_id, an_execution("1", executed_at=EARLIER), an_execution("3"), closing, funding=funding)
    ledger.record(account_id, recorded, later)
    unattributed = an_execution("4", executed_at=later)
    ledger.record(account_id, of_flow(None, unattributed), later)

    rows = ledger.recorded_after(account_id, EARLIER)

    assert [(entry.execution, entry.flow_id) for entry in rows.entries] == [
        (recorded.entries[1].execution, flow_id),
        (closing, flow_id),
        (unattributed, None),
    ]
    assert [entry.kind for entry in rows.entries] == [
        ExecutionKind.FLOW_ORDER,
        ExecutionKind.FLOW_ORDER,
        ExecutionKind.UNATTRIBUTED,
    ]
    assert rows.funding == funding[1:]


def test_the_rows_recorded_after_a_moment_are_only_those_of_the_account(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    _, other_account = new_account(database)
    ledger = SqlAlchemyFlowLedgerAdapter(database, tenant_id)
    ledger.record(account_id, of_flow(None, an_execution("1")), READ_AT)

    assert ledger.recorded_after(other_account, EARLIER) == AccountLedger((), ())


def test_the_rows_of_an_account_by_instant_are_served_by_an_index(database: Engine) -> None:
    query = text("SELECT indexname, indexdef FROM pg_indexes WHERE indexname IN :names")
    names = ("account_fills_of_account", "account_funding_of_account")
    with database.connect() as connection:
        rows = connection.execute(query.bindparams(bindparam("names", expanding=True)), {"names": names})
        indexes = {str(name): str(definition) for name, definition in rows}

    assert sorted(indexes) == list(names)
    assert "(tenant_id, account_id, executed_at DESC)" in indexes["account_fills_of_account"]
    assert "(tenant_id, account_id, paid_at DESC)" in indexes["account_funding_of_account"]


# ADR movimenti-del-conto-nel-registro-con-cursore: the movements of the balance are rows of the ledger.
def test_the_movements_enter_the_ledger_once_and_move_the_cursor(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    ledger = SqlAlchemyFlowLedgerAdapter(database, tenant_id)
    deposit = BalanceMovement("0x1", Decimal("500.5"), READ_AT)
    withdrawal = BalanceMovement("0x2", Decimal(-300), EARLIER)
    recorded = AccountLedger((), (), (deposit, withdrawal))

    added = ledger.record(account_id, recorded, READ_AT)
    again = ledger.record(account_id, recorded, READ_AT)

    assert added.movements == (deposit, withdrawal)
    assert again.movements == ()
    assert ledger.cursor(account_id) == READ_AT
    assert ledger.recorded_since(account_id, READ_AT).movements == frozenset({("0x1", READ_AT)})


def test_two_movements_with_the_same_identifier_at_different_moments_are_both_kept(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    ledger = SqlAlchemyFlowLedgerAdapter(database, tenant_id)
    first, second = BalanceMovement("0x0", Decimal(1), EARLIER), BalanceMovement("0x0", Decimal(2), READ_AT)

    added = ledger.record(account_id, AccountLedger((), (), (first, second)), READ_AT)

    assert added.movements == (first, second)


def test_the_movements_recorded_after_a_moment_are_read_back_oldest_first(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    _, other_account = new_account(database)
    ledger = SqlAlchemyFlowLedgerAdapter(database, tenant_id)
    later = READ_AT + timedelta(minutes=1)
    movements = (
        BalanceMovement("0x3", Decimal(7), later),
        BalanceMovement("0x1", Decimal(5), EARLIER),
        BalanceMovement("0x2", Decimal(-2), READ_AT),
    )
    ledger.record(account_id, AccountLedger((), (), movements), later)

    assert ledger.recorded_after(account_id, EARLIER).movements == (movements[2], movements[0])
    assert ledger.recorded_after(other_account, EARLIER) == AccountLedger((), ())


def test_the_movements_of_an_account_by_instant_are_served_by_an_index(database: Engine) -> None:
    query = text("SELECT indexdef FROM pg_indexes WHERE indexname = 'account_movements_of_account'")
    with database.connect() as connection:
        definition = connection.execute(query).scalar_one()

    assert "(tenant_id, account_id, moved_at DESC)" in str(definition)


def test_a_late_cycle_never_moves_the_cursor_back(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    ledger = SqlAlchemyFlowLedgerAdapter(database, tenant_id)
    ledger.record(account_id, of_flow(None, an_execution("2")), READ_AT)

    ledger.record(account_id, of_flow(None, an_execution("1", executed_at=EARLIER)), EARLIER)

    assert ledger.cursor(account_id) == READ_AT


def test_an_account_without_a_ledger_has_no_cursor(database: Engine) -> None:
    tenant_id, account_id = new_account(database)

    assert SqlAlchemyFlowLedgerAdapter(database, tenant_id).cursor(account_id) is None


def test_another_tenant_sees_nothing_of_the_ledger(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    bruno, _ = new_account(database)
    flow_id = FlowId.new()
    recorded = AccountLedger(
        of_flow(flow_id, an_execution("1")).entries, (), (BalanceMovement("0x1", Decimal(1), READ_AT),)
    )
    SqlAlchemyFlowLedgerAdapter(database, tenant_id).record(account_id, recorded, READ_AT)
    theirs = SqlAlchemyFlowLedgerAdapter(database, bruno)

    assert theirs.cursor(account_id) is None
    assert theirs.totals_of([flow_id]) == {}
    assert theirs.recorded_since(account_id, EARLIER) == LedgerKeys()
    assert theirs.recorded_after(account_id, EARLIER) == AccountLedger((), ())


def test_the_movements_of_an_account_of_another_tenant_cannot_be_written(database: Engine) -> None:
    _, account_id = new_account(database)
    bruno, _ = new_account(database)
    movements = AccountLedger((), (), (BalanceMovement("0x1", Decimal(1), READ_AT),))

    with pytest.raises(IntegrityError, match="account_movements_account_of_tenant"):
        SqlAlchemyFlowLedgerAdapter(database, bruno).record(account_id, movements, READ_AT)


def test_the_ledger_of_an_account_of_another_tenant_cannot_be_written(database: Engine) -> None:
    _, account_id = new_account(database)
    bruno, _ = new_account(database)

    with pytest.raises(IntegrityError, match="account_fills_account_of_tenant"):
        SqlAlchemyFlowLedgerAdapter(database, bruno).record(account_id, of_flow(None, an_execution("1")), READ_AT)


def test_the_history_cannot_be_changed_by_the_application(database: Engine) -> None:
    tenant_id, account_id = new_account(database)
    SqlAlchemyFlowLedgerAdapter(database, tenant_id).record(account_id, of_flow(None, an_execution("1")), READ_AT)

    statements = (
        "UPDATE account_fills SET fee = 0",
        "DELETE FROM account_fills",
        "UPDATE account_funding SET amount = 0",
        "DELETE FROM account_funding",
        "UPDATE account_movements SET amount = 0",
        "DELETE FROM account_movements",
    )
    for statement in statements:
        with database.begin() as connection:
            connection.execute(select(func.set_config("app.tenant_id", str(tenant_id.value), True)))
            with pytest.raises(ProgrammingError, match="permission denied"):
                connection.execute(text(statement))


def two_flows_of(database: Engine) -> tuple[TenantId, UUID, FlowId, FlowId]:
    tenant_id, account_id = new_account(database)
    flows = SqlAlchemyFlowRepositoryAdapter(database, tenant_id)
    first, second = (a_flow(tenant_id, name=name, account_id=account_id) for name in ("alfa", "beta"))
    flows.add(first)
    flows.add(second)
    return tenant_id, account_id, first.id, second.id


def a_quota(flow_id: FlowId, size: str) -> AssetQuota:
    return AssetQuota(flow_id, "BTC", Decimal(size), Decimal("100.5"), 3)


def test_the_quotas_of_an_account_are_replaced_with_the_ledger_and_seen_by_their_tenant_only(
    database: Engine,
) -> None:
    """ADR quote-dei-flussi-su-un-asset-condiviso."""
    tenant_id, account_id, alfa, beta = two_flows_of(database)
    ledger = SqlAlchemyFlowLedgerAdapter(database, tenant_id)
    first = (a_quota(alfa, "10"), a_quota(beta, "-4"))
    ledger.record(account_id, AccountLedger((), (), quotas=QuotaChange((), first)), EARLIER)

    ledger.record(account_id, AccountLedger((), (), quotas=QuotaChange(first, first[1:])), READ_AT)

    other, _ = new_account(database)
    assert ledger.quotas_of(account_id) == first[1:]
    assert SqlAlchemyFlowLedgerAdapter(database, other).quotas_of(account_id) == ()


def test_quotas_moved_meanwhile_record_nothing(database: Engine) -> None:
    tenant_id, account_id, alfa, _ = two_flows_of(database)
    ledger = SqlAlchemyFlowLedgerAdapter(database, tenant_id)
    stale = AccountLedger(
        (LedgerEntry(an_execution("1"), alfa, ExecutionKind.FLOW_ORDER, True),),
        (),
        quotas=QuotaChange((a_quota(alfa, "1"),), (a_quota(alfa, "2"),)),
    )

    with pytest.raises(FlowQuotaConflictError):
        ledger.record(account_id, stale, READ_AT)

    assert (ledger.cursor(account_id), ledger.totals_of([alfa])) == (None, {})


def test_the_totals_take_the_pnl_of_the_quota_and_a_payment_enters_once_for_each_share(database: Engine) -> None:
    tenant_id, account_id, alfa, beta = two_flows_of(database)
    ledger = SqlAlchemyFlowLedgerAdapter(database, tenant_id)
    entry = LedgerEntry(
        an_execution("1", realized_pnl=Decimal(7)), alfa, ExecutionKind.FLOW_ORDER, True, quota_pnl=Decimal(200)
    )
    shares = tuple(
        FundingEntry(FundingPayment("BTC", Decimal(amount), READ_AT), flow_id, share=True)
        for flow_id, amount in ((alfa, "-1"), (beta, "0.4"))
    )
    recorded = AccountLedger((entry,), shares)

    added = ledger.record(account_id, recorded, READ_AT)
    again = ledger.record(account_id, recorded, READ_AT)

    totals = ledger.totals_of([alfa, beta])
    assert (added.funding, again.funding) == (shares, ())
    assert (totals[alfa].realized_pnl, totals[alfa].funding, totals[beta].funding) == (
        Decimal(200),
        Decimal(-1),
        Decimal("0.4"),
    )
    assert ledger.recomputed_totals(alfa) == totals[alfa]
    read = ledger.recorded_after(account_id, EARLIER)
    assert ([e.flow_pnl for e in read.entries], read.funding) == ([Decimal(200)], shares)


def test_an_execution_divided_among_quotas_enters_once_for_each_part_with_its_protection(database: Engine) -> None:
    """ADR comandi-liquidazione-e-riconciliazione-sulle-quote."""
    tenant_id, account_id, alfa, beta = two_flows_of(database)
    ledger = SqlAlchemyFlowLedgerAdapter(database, tenant_id)
    execution = an_execution("shared", size=Decimal(-3))
    parts = tuple(
        LedgerEntry(
            replace(execution, size=Decimal(size)),
            flow_id,
            ExecutionKind.FLOW_ORDER,
            platform_order=True,
            protection=CloseReason.STOP_LOSS,
            quota_pnl=Decimal(size),
            share=True,
        )
        for flow_id, size in ((alfa, -2), (beta, -1))
    )

    first = ledger.record(account_id, AccountLedger(parts, ()), READ_AT)
    again = ledger.record(account_id, AccountLedger(parts, ()), READ_AT)

    read = ledger.recorded_after(account_id, EARLIER).entries
    assert (len(first.entries), again.entries) == (2, ())
    assert {(entry.flow_id, entry.share, entry.protection, entry.flow_pnl) for entry in read} == {
        (alfa, True, CloseReason.STOP_LOSS, Decimal(-2)),
        (beta, True, CloseReason.STOP_LOSS, Decimal(-1)),
    }

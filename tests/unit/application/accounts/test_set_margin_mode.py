from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from autotrading.application.accounts.errors import (
    AccountNotFoundError,
    MarginModeChangeWithOpenActivityError,
    WorkerUnavailableError,
)
from autotrading.application.accounts.set_margin_mode import SetMarginModeCommand, SetMarginModeUseCase
from autotrading.domain.accounts.account import Account
from autotrading.domain.accounts.account_id import AccountId
from autotrading.domain.accounts.position import Position, PositionSide
from autotrading.domain.margin_mode import MarginMode
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.flow_link import FlowLink
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.order import OrderOrigin, OrderSource
from autotrading.domain.orders.waiting_order import WaitingOrder
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.account_repository import AccountStore, InMemoryAccountRepositoryAdapter
from tests.fakes.account_state import InMemoryAccountStateAdapter
from tests.fakes.waiting_orders import InMemoryWaitingOrderRepositoryAdapter, WaitingOrderStore
from tests.support.accounts import an_account

ANNA, BRUNO = TenantId.new(), TenantId.new()
NOW = datetime(2026, 12, 30, tzinfo=UTC)
LONG = Position("BTC", PositionSide.LONG, Decimal("0.01"), 2, Decimal(90000), Decimal(90000), Decimal(0), None)


@pytest.fixture
def store() -> AccountStore:
    return AccountStore()


def saved(store: AccountStore) -> Account:
    account = an_account(ANNA)
    store.accounts.append(account)
    return account


def a_waiting_order_on(account_id: AccountId) -> WaitingOrderStore:
    order = LimitOrder("BTC", Direction.LONG, Decimal("0.01"), Decimal(89000))
    source = OrderSource(OrderOrigin.FLOW, flow=FlowLink(uuid4(), NOW, "BTC"))
    store = WaitingOrderStore()
    InMemoryWaitingOrderRepositoryAdapter(store, ANNA).add(WaitingOrder(account_id.value, source, 2, order, NOW))
    return store


def choose(
    store: AccountStore,
    account_id: AccountId,
    mode: MarginMode,
    state: InMemoryAccountStateAdapter | None = None,
    waiting: WaitingOrderStore | None = None,
) -> None:
    use_case = SetMarginModeUseCase(
        InMemoryAccountRepositoryAdapter(store, ANNA),
        state or InMemoryAccountStateAdapter(),
        InMemoryWaitingOrderRepositoryAdapter(waiting or WaitingOrderStore(), ANNA),
    )
    use_case.execute(SetMarginModeCommand(account_id, mode))


def test_the_margin_of_an_account_with_nothing_open_or_waiting_is_changed(store: AccountStore) -> None:
    account = saved(store)

    choose(store, account.id, MarginMode.CROSS)

    assert store.accounts == [account.with_margin_mode(MarginMode.CROSS)]


@pytest.mark.parametrize("activity", ["position", "waiting order"])
def test_the_margin_is_not_changed_with_something_open_or_waiting(store: AccountStore, activity: str) -> None:
    account = saved(store)
    state = InMemoryAccountStateAdapter(LONG) if activity == "position" else InMemoryAccountStateAdapter()
    waiting = a_waiting_order_on(account.id) if activity == "waiting order" else WaitingOrderStore()

    with pytest.raises(MarginModeChangeWithOpenActivityError) as refused:
        choose(store, account.id, MarginMode.CROSS, state, waiting)

    assert refused.value.status_code == 409
    assert str(refused.value) == "il margine si cambia solo senza posizioni aperte né ordini in attesa"
    assert store.accounts == [account]


def test_choosing_the_margin_the_account_has_changes_nothing_and_reads_nothing(store: AccountStore) -> None:
    account = saved(store)
    unreachable = InMemoryAccountStateAdapter()
    unreachable.reachable = False

    choose(store, account.id, MarginMode.ISOLATED, unreachable)

    assert store.accounts == [account]


def test_a_state_that_cannot_be_read_leaves_the_margin_as_it_was(store: AccountStore) -> None:
    account = saved(store)
    unreachable = InMemoryAccountStateAdapter()
    unreachable.reachable = False

    with pytest.raises(WorkerUnavailableError):
        choose(store, account.id, MarginMode.CROSS, unreachable)

    assert store.accounts == [account]


def test_the_account_of_another_tenant_is_not_found(store: AccountStore) -> None:
    other = an_account(BRUNO)
    store.accounts.append(other)

    with pytest.raises(AccountNotFoundError):
        choose(store, other.id, MarginMode.CROSS)

    assert store.accounts == [other]

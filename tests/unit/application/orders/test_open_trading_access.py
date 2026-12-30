"""What signs the orders of an account: opened in the worker, or nothing to open without credentials (R6.3.2)."""

import pytest

from autotrading.application.orders.open_trading_access import OpenTradingAccessCommand, OpenTradingAccessUseCase
from autotrading.domain.margin_mode import MarginMode
from autotrading.domain.orders.trading_access import TradingAccess
from tests.fakes.account_repository import InMemoryAccountRepositoryAdapter
from tests.fakes.credential_opener import FakeCredentialOpenerAdapter
from tests.support.accounts import SIMULATED, a_simulated_account
from tests.support.worker import TENANT, Worker


def test_an_account_without_credentials_is_reached_by_its_identifier_without_opening_anything() -> None:
    worker = Worker()
    account = a_simulated_account(TENANT)
    worker.store.accounts.append(account)
    opener = FakeCredentialOpenerAdapter(worker.vault)
    use_case = OpenTradingAccessUseCase(InMemoryAccountRepositoryAdapter(worker.store, TENANT), opener)

    access = use_case.execute(OpenTradingAccessCommand(account.id.value))

    assert access == TradingAccess.without_credentials(SIMULATED, account.id.value)
    assert opener.opened_accesses == []
    assert opener.register.openings == []


def test_an_account_with_credentials_is_opened() -> None:
    worker = Worker()
    account = worker.saved_account()
    opener = FakeCredentialOpenerAdapter(worker.vault)
    use_case = OpenTradingAccessUseCase(InMemoryAccountRepositoryAdapter(worker.store, TENANT), opener)

    access = use_case.execute(OpenTradingAccessCommand(account.id.value))

    assert access.account_id is None
    assert len(opener.opened_accesses) == 1


@pytest.mark.parametrize("chosen", [MarginMode.ISOLATED, MarginMode.CROSS])
@pytest.mark.parametrize("simulated", [True, False])
def test_the_access_carries_the_margin_mode_chosen_for_the_account(chosen: MarginMode, simulated: bool) -> None:
    worker = Worker()
    account = a_simulated_account(TENANT) if simulated else worker.saved_account()
    if simulated:
        worker.store.accounts.append(account)
    worker.store.accounts[worker.store.accounts.index(account)] = account.with_margin_mode(chosen)
    opener = FakeCredentialOpenerAdapter(worker.vault)
    use_case = OpenTradingAccessUseCase(InMemoryAccountRepositoryAdapter(worker.store, TENANT), opener)

    access = use_case.execute(OpenTradingAccessCommand(account.id.value))

    assert access.margin_mode is chosen

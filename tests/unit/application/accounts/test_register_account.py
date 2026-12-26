import logging
from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from autotrading.application.accounts.errors import (
    AccountNameInUseError,
    CredentialFieldMalformedError,
    ExchangeRejectedCredentialsError,
    ExchangeUnavailableError,
    KeyExpiryReadByAdapterError,
    UnsupportedExchangeError,
    VirtualBalanceNotHeldError,
)
from autotrading.application.accounts.register_account import (
    RegisterAccountCommand,
    RegisterAccountUseCase,
    RegistrationPorts,
)
from autotrading.domain.accounts.account_name import AccountName
from autotrading.domain.accounts.balance import Balance
from autotrading.domain.accounts.credentials import Credentials
from autotrading.domain.accounts.errors import (
    AccountNameRequiredError,
    CredentialsRequiredError,
    ExchangeRequiredError,
    UnknownCredentialFieldError,
    VirtualBalanceRequiredError,
)
from autotrading.domain.accounts.exchange_account import ExchangeAccount
from autotrading.domain.accounts.exchange_name import ExchangeName
from autotrading.domain.accounts.key_expiry import KeyExpiry
from autotrading.domain.accounts.sealed_credentials import SealedCredentials
from autotrading.domain.errors import DomainError
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.account_repository import AccountStore, InMemoryAccountRepositoryAdapter
from tests.fakes.credential_sealer import FakeCredentialSealerAdapter
from tests.fakes.exchange import REDACTED_REJECTION, FakeExchangeAdapter, rejection_message
from tests.fakes.simulated_exchange import SIMULATED, InMemorySimulatedExchangeAdapter, SimulatedExchangeStore
from tests.support.accounts import an_account
from tests.support.credentials import HYPERLIQUID_FIELDS, credentials_of
from tests.support.platform import HYPERLIQUID, new_credentials, registration

TENANT = TenantId.new()


@pytest.fixture
def store() -> AccountStore:
    return AccountStore()


@pytest.fixture
def repository(store: AccountStore) -> InMemoryAccountRepositoryAdapter:
    return InMemoryAccountRepositoryAdapter(store, TENANT)


@pytest.fixture
def exchange() -> FakeExchangeAdapter:
    return FakeExchangeAdapter()


@pytest.fixture
def use_case(repository: InMemoryAccountRepositoryAdapter, exchange: FakeExchangeAdapter) -> RegisterAccountUseCase:
    ports = RegistrationPorts(repository, FakeCredentialSealerAdapter(TENANT), {HYPERLIQUID: exchange}, {})
    return RegisterAccountUseCase(TENANT, ports)


def accepted(exchange: FakeExchangeAdapter, name: str = "test-1") -> RegisterAccountCommand:
    credentials = new_credentials()
    exchange.accept(credentials, Decimal("250.50"))
    return registration(name, HYPERLIQUID, credentials)


def test_saves_the_account_in_the_tenant_with_sealed_credentials(
    use_case: RegisterAccountUseCase, exchange: FakeExchangeAdapter, store: AccountStore
) -> None:
    command = accepted(exchange)

    result = use_case.execute(command)

    assert store.accounts == [result.account]
    assert result.account.tenant_id == TENANT
    assert (result.account.name, result.account.exchange) == (AccountName("test-1"), ExchangeName(HYPERLIQUID))
    assert command.credentials["secret_key"].encode() not in result.account.credentials.ciphertext


def test_reports_the_balance_read_at_registration(
    use_case: RegisterAccountUseCase, exchange: FakeExchangeAdapter
) -> None:
    assert use_case.execute(accepted(exchange)).balance == Balance(Decimal("250.50"), "USDC")


def test_rejected_credentials_save_nothing_and_keep_the_exchange_message(
    use_case: RegisterAccountUseCase, store: AccountStore
) -> None:
    with pytest.raises(ExchangeRejectedCredentialsError) as raised:
        use_case.execute(registration("test-2", HYPERLIQUID, new_credentials()))

    assert raised.value.exchange_message == REDACTED_REJECTION
    assert store.accounts == []


def test_a_field_of_the_wrong_shape_keeps_its_name_and_its_reason_masked(
    use_case: RegisterAccountUseCase, exchange: FakeExchangeAdapter, store: AccountStore
) -> None:
    command = registration("test-3", HYPERLIQUID, new_credentials())
    address = command.credentials["account_address"]
    exchange.refusal = CredentialFieldMalformedError("secret_key", f"chiave non valida per {address}")

    with pytest.raises(CredentialFieldMalformedError) as raised:
        use_case.execute(command)

    assert raised.value.details == {"exchange_message": "chiave non valida per ***", "field": "secret_key"}
    assert store.accounts == []


def test_an_unreachable_exchange_saves_nothing(
    use_case: RegisterAccountUseCase, exchange: FakeExchangeAdapter, store: AccountStore
) -> None:
    command = accepted(exchange)
    exchange.reachable = False

    with pytest.raises(ExchangeUnavailableError):
        use_case.execute(command)

    assert store.accounts == []


def test_an_unsupported_exchange_lists_the_supported_ones_without_calling_any(
    use_case: RegisterAccountUseCase, exchange: FakeExchangeAdapter
) -> None:
    with pytest.raises(UnsupportedExchangeError) as raised:
        use_case.execute(registration("test-4", "Binance", new_credentials()))

    assert (raised.value.exchange, raised.value.supported) == (ExchangeName("Binance"), (HYPERLIQUID,))
    assert exchange.requests == []


def test_a_name_in_use_is_refused_before_asking_the_exchange(
    use_case: RegisterAccountUseCase, exchange: FakeExchangeAdapter
) -> None:
    use_case.execute(accepted(exchange))
    second = accepted(exchange)
    asked_before = len(exchange.requests)

    with pytest.raises(AccountNameInUseError) as raised:
        use_case.execute(second)

    assert raised.value.name == AccountName("test-1")
    assert len(exchange.requests) == asked_before


def test_a_name_taken_by_a_concurrent_request_is_refused_at_save(
    use_case: RegisterAccountUseCase,
    exchange: FakeExchangeAdapter,
    repository: InMemoryAccountRepositoryAdapter,
    store: AccountStore,
) -> None:
    rival = an_account(TENANT, sealed=SealedCredentials(1, b"r"))
    repository.take_name_before_next_add(rival)

    with pytest.raises(AccountNameInUseError):
        use_case.execute(accepted(exchange))

    assert store.accounts == [rival]


@pytest.mark.parametrize(
    ("command", "error"),
    [
        (RegisterAccountCommand("", HYPERLIQUID, credentials_of("0xa", "0xb")), AccountNameRequiredError),
        (RegisterAccountCommand("test-5", " ", credentials_of("0xa", "0xb")), ExchangeRequiredError),
        (RegisterAccountCommand("test-5", HYPERLIQUID, credentials_of("", "")), CredentialsRequiredError),
    ],
    ids=["name", "exchange", "credentials"],
)
def test_missing_data_is_refused_without_calling_the_exchange(
    use_case: RegisterAccountUseCase,
    exchange: FakeExchangeAdapter,
    command: RegisterAccountCommand,
    error: type[DomainError],
) -> None:
    with pytest.raises(error):
        use_case.execute(command)

    assert exchange.requests == []


def test_the_command_never_shows_the_credentials() -> None:
    command = RegisterAccountCommand("test-1", HYPERLIQUID, credentials_of("0xaddress", "0xsecret"))

    assert "0xaddress" not in repr(command)
    assert "0xsecret" not in repr(command)


def test_the_account_remembers_which_exchange_account_its_credentials_operate(
    use_case: RegisterAccountUseCase, exchange: FakeExchangeAdapter
) -> None:
    command = accepted(exchange)

    account = use_case.execute(command).account

    assert account.exchange_account == ExchangeAccount.of(Credentials(command.credentials), HYPERLIQUID_FIELDS)


def test_a_registration_is_recorded_by_account_id_only(
    use_case: RegisterAccountUseCase, exchange: FakeExchangeAdapter, caplog: pytest.LogCaptureFixture
) -> None:
    logging.getLogger("autotrading.accounts").disabled = False

    with caplog.at_level(logging.INFO, logger="autotrading.accounts"):
        account = use_case.execute(accepted(exchange)).account

    (record,) = caplog.records
    assert record.getMessage() == "conto registrato"
    assert record.__dict__["account_id"] == str(account.id.value)


def test_the_account_keeps_the_expiry_the_exchange_reads_for_its_credentials(
    use_case: RegisterAccountUseCase, exchange: FakeExchangeAdapter, store: AccountStore
) -> None:
    command = accepted(exchange)
    exchange.valid_until(Credentials(command.credentials), date(2026, 12, 30))

    use_case.execute(command)

    assert store.accounts[0].expiry == KeyExpiry.read(date(2026, 12, 30))


def test_an_exchange_that_reads_no_expiry_for_the_credentials_leaves_it_unknown(
    use_case: RegisterAccountUseCase, exchange: FakeExchangeAdapter, store: AccountStore
) -> None:
    exchange.reads_expiry = True

    use_case.execute(accepted(exchange))

    assert store.accounts[0].expiry is None


def test_the_account_keeps_the_expiry_the_user_gives_when_the_exchange_reads_none(
    use_case: RegisterAccountUseCase, exchange: FakeExchangeAdapter, store: AccountStore
) -> None:
    command = replace(accepted(exchange), expires_on=date(2026, 12, 15))

    use_case.execute(command)

    assert store.accounts[0].expiry == KeyExpiry.entered(date(2026, 12, 15))


def test_a_date_given_for_credentials_whose_expiry_the_exchange_reads_is_refused(
    use_case: RegisterAccountUseCase, exchange: FakeExchangeAdapter, store: AccountStore
) -> None:
    exchange.reads_expiry = True

    with pytest.raises(KeyExpiryReadByAdapterError) as raised:
        use_case.execute(replace(accepted(exchange), expires_on=date(2026, 12, 15)))

    assert raised.value.status_code == 409
    assert store.accounts == []


def test_a_refusal_while_reading_the_expiry_keeps_the_text_of_the_exchange_masked(
    use_case: RegisterAccountUseCase, exchange: FakeExchangeAdapter, store: AccountStore
) -> None:
    command = accepted(exchange)
    exchange.reads_expiry = True
    exchange.expiry_refusal = ExchangeRejectedCredentialsError(rejection_message(Credentials(command.credentials)))

    with pytest.raises(ExchangeRejectedCredentialsError) as raised:
        use_case.execute(command)

    assert raised.value.exchange_message == REDACTED_REJECTION
    assert store.accounts == []


def simulated_registration(
    repository: InMemoryAccountRepositoryAdapter, exchange: FakeExchangeAdapter
) -> tuple[RegisterAccountUseCase, InMemorySimulatedExchangeAdapter]:
    simulated = InMemorySimulatedExchangeAdapter(SimulatedExchangeStore(), TENANT)
    ports = RegistrationPorts(
        repository,
        FakeCredentialSealerAdapter(TENANT),
        {HYPERLIQUID: exchange, SIMULATED: simulated},
        {SIMULATED: simulated},
    )
    return RegisterAccountUseCase(TENANT, ports), simulated


def test_an_account_of_an_exchange_with_a_virtual_balance_starts_from_the_balance_given(
    repository: InMemoryAccountRepositoryAdapter, exchange: FakeExchangeAdapter, store: AccountStore
) -> None:
    use_case, simulated = simulated_registration(repository, exchange)

    result = use_case.execute(RegisterAccountCommand("prova", SIMULATED, {}, virtual_balance=Decimal(1000)))

    assert result.balance == Balance(Decimal(1000), "USDC")
    assert store.accounts == [result.account]
    assert result.account.credentials == SealedCredentials.none()
    assert simulated.book_of(result.account.id.value).account.balance == Decimal(1000)


def test_an_exchange_with_a_virtual_balance_asks_it(
    repository: InMemoryAccountRepositoryAdapter, exchange: FakeExchangeAdapter, store: AccountStore
) -> None:
    use_case, _ = simulated_registration(repository, exchange)

    with pytest.raises(VirtualBalanceRequiredError):
        use_case.execute(RegisterAccountCommand("prova", SIMULATED, {}))

    assert store.accounts == []


def test_an_exchange_without_credentials_refuses_any(
    repository: InMemoryAccountRepositoryAdapter, exchange: FakeExchangeAdapter, store: AccountStore
) -> None:
    use_case, _ = simulated_registration(repository, exchange)

    with pytest.raises(UnknownCredentialFieldError):
        use_case.execute(RegisterAccountCommand("prova", SIMULATED, {"secret_key": "0x1"}, virtual_balance=Decimal(5)))

    assert store.accounts == []


def test_an_exchange_with_funds_refuses_a_virtual_balance(
    use_case: RegisterAccountUseCase, exchange: FakeExchangeAdapter, store: AccountStore
) -> None:
    command = replace(accepted(exchange), virtual_balance=Decimal(1000))

    with pytest.raises(VirtualBalanceNotHeldError):
        use_case.execute(command)

    assert store.accounts == []


def test_a_virtual_balance_for_an_exchange_with_funds_is_refused_before_its_credentials_are_looked_at(
    use_case: RegisterAccountUseCase, store: AccountStore
) -> None:
    command = RegisterAccountCommand("prova", HYPERLIQUID, {}, None, Decimal(1000))

    with pytest.raises(VirtualBalanceNotHeldError):
        use_case.execute(command)

    assert store.accounts == []

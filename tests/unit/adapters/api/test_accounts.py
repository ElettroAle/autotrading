from decimal import Decimal
from typing import TypedDict

import httpx2
import pytest
from fastapi.testclient import TestClient

from autotrading.adapters.inbound.api.accounts import AccountRegistrationRequest
from autotrading.adapters.inbound.api.app import HealthReport, create_api
from autotrading.application.tenancy.resolve_tenant import ResolveTenantUseCase
from tests.fakes.exchange import REDACTED_REJECTION
from tests.fakes.simulated_exchange import SIMULATED
from tests.support.identity_provider import IdentityProvider
from tests.support.platform import HYPERLIQUID, Platform
from tests.support.problems import reason_of


@pytest.fixture
def platform() -> Platform:
    return Platform()


@pytest.fixture
def client(platform: Platform) -> TestClient:
    provider = IdentityProvider()
    api = create_api(
        HealthReport("1.0.0", "dev"),
        ResolveTenantUseCase(platform.tenants),
        platform.for_tenant,
        provider.authentication(),
    )
    anna = platform.directory.person("anna")
    anna.roles.add("Utente")
    token = provider.token_for(anna)
    return TestClient(api, headers={"Authorization": f"Bearer {token}"})


def register(client: TestClient, **body: object) -> httpx2.Response:
    response: httpx2.Response = client.post("/accounts", json=body)
    return response


class AccountBody(TypedDict):
    """The body of the registration of an account."""

    name: str
    exchange: str
    credentials: dict[str, str]


def accepted_body(platform: Platform, name: str = "test-1") -> AccountBody:
    credentials = platform.accepted_credentials()
    return {
        "name": name,
        "exchange": HYPERLIQUID,
        "credentials": dict(credentials.values),
    }


def test_registers_the_account_and_reports_the_balance(client: TestClient, platform: Platform) -> None:
    response = register(client, **accepted_body(platform))

    saved = platform.accounts_of("anna")
    assert response.status_code == 201
    assert response.json() == {
        "id": str(saved[0].id.value),
        "name": "test-1",
        "exchange": HYPERLIQUID,
        "balance": {"amount": "1000.00", "currency": "USDC"},
    }


def test_the_answer_never_carries_the_credentials(client: TestClient, platform: Platform) -> None:
    body = accepted_body(platform)

    text = register(client, **body).text

    assert body["credentials"]["secret_key"] not in text
    assert body["credentials"]["account_address"] not in text


def test_rejected_credentials_report_the_reason_and_the_exchange_message(
    client: TestClient, platform: Platform
) -> None:
    body = accepted_body(platform)
    body["credentials"]["secret_key"] = "0x" + "ee" * 32

    response = register(client, **body)

    assert response.status_code == 422
    assert reason_of(response) == {
        "detail": "credenziali rifiutate dall'exchange",
        "exchange_message": REDACTED_REJECTION,
    }


def test_an_unsupported_exchange_lists_the_supported_ones(client: TestClient, platform: Platform) -> None:
    response = register(client, **accepted_body(platform) | {"exchange": "Binance"})

    assert (response.status_code, reason_of(response)) == (
        422,
        {"detail": "exchange non supportato", "supported": [HYPERLIQUID]},
    )


def test_a_name_in_use_is_a_conflict(client: TestClient, platform: Platform) -> None:
    register(client, **accepted_body(platform))

    response = register(client, **accepted_body(platform))

    assert (response.status_code, reason_of(response)) == (409, {"detail": "nome del conto già in uso"})


def test_an_unreachable_exchange_asks_to_retry(client: TestClient, platform: Platform) -> None:
    body = accepted_body(platform)
    platform.hyperliquid.reachable = False

    response = register(client, **body)

    assert (response.status_code, reason_of(response)) == (503, {"detail": "exchange non raggiungibile, riprovare"})


@pytest.mark.parametrize(
    ("missing", "reason"),
    [("name", "nome obbligatorio"), ("exchange", "exchange obbligatorio"), ("credentials", "credenziali obbligatorio")],
)
def test_missing_data_is_named(client: TestClient, platform: Platform, missing: str, reason: str) -> None:
    body: dict[str, object] = dict(accepted_body(platform))
    del body[missing]

    response = register(client, **body)

    assert (response.status_code, reason_of(response)) == (422, {"detail": reason})


def test_a_missing_field_of_the_exchange_is_named_by_its_label(client: TestClient, platform: Platform) -> None:
    """R2.3.9: the reason names the field the exchange declares, and the answer points at it."""
    body = accepted_body(platform)
    del body["credentials"]["secret_key"]

    response = register(client, **body)

    assert (response.status_code, reason_of(response)) == (
        422,
        {"detail": "chiave dell'API wallet obbligatorio", "field": "secret_key"},
    )


def test_a_field_the_exchange_does_not_declare_is_refused(client: TestClient, platform: Platform) -> None:
    body = accepted_body(platform)
    body["credentials"]["memo"] = "x"

    response = register(client, **body)

    assert (response.status_code, reason_of(response)) == (
        422,
        {"detail": "campo delle credenziali non previsto: memo", "field": "memo"},
    )


def test_a_malformed_request_never_echoes_what_was_sent(client: TestClient) -> None:
    secret = "0x" + "ab" * 32

    response = register(
        client, name="test-1", exchange=HYPERLIQUID, credentials={"account_address": "0x1", "secret_key": {"k": secret}}
    )

    assert response.status_code == 422
    assert secret not in response.text
    assert response.json()["errors"][0]["loc"] == ["body", "credentials", "secret_key"]


def test_the_request_representation_never_shows_the_credentials() -> None:
    request = AccountRegistrationRequest(
        name="test-1", exchange=HYPERLIQUID, credentials={"account_address": "0xaddr", "secret_key": "0xsk"}
    )

    shown = repr(request)

    assert "0xaddr" not in shown
    assert "0xsk" not in shown


def test_the_registration_keeps_the_expiry_the_user_gives(client: TestClient, platform: Platform) -> None:
    response = register(client, **accepted_body(platform), expires_on="2026-12-15")

    assert response.status_code == 201
    assert client.get("/accounts").json()[0]["expiry"] == {"expires_on": "2026-12-15", "source": "entered"}


def test_registers_an_account_of_the_simulated_exchange_from_its_virtual_balance(
    client: TestClient, platform: Platform
) -> None:
    platform.offers_simulated_exchange()

    response = register(client, name="prova", exchange=SIMULATED, credentials={}, virtual_balance="1000")

    balance = response.json()["balance"]
    assert (response.status_code, Decimal(balance["amount"]), balance["currency"]) == (201, Decimal(1000), "USDC")


def test_a_virtual_balance_for_an_exchange_without_one_is_refused(client: TestClient, platform: Platform) -> None:
    response = register(client, **accepted_body(platform), virtual_balance="1000")

    assert response.status_code == 409
    assert platform.accounts_of("anna") == []


def test_resets_the_virtual_balance_of_a_simulated_account(client: TestClient, platform: Platform) -> None:
    platform.offers_simulated_exchange()
    register(client, name="prova", exchange=SIMULATED, credentials={}, virtual_balance="1000")
    [account] = platform.accounts_of("anna")

    response = client.put(f"/accounts/{account.id.value}/virtual-balance", json={"balance": "250"})

    assert response.status_code == 204
    assert Decimal(client.get(f"/accounts/{account.id.value}/state").json()["balance"]["amount"]) == Decimal(250)


def test_the_reset_of_an_account_without_a_virtual_balance_is_refused(client: TestClient, platform: Platform) -> None:
    register(client, **accepted_body(platform))
    [account] = platform.accounts_of("anna")

    response = client.put(f"/accounts/{account.id.value}/virtual-balance", json={"balance": "250"})

    assert response.status_code == 409

"""The account tool registers a simulated account for the tenant of the token with the use case of the API, never with
credentials (ADR strumento-mcp-per-il-conto-simulato)."""

from decimal import Decimal

import pytest
from mcp.types import Tool

from autotrading.adapters.inbound.mcp.account_views import SimulatedAccountView
from autotrading.application.accounts.register_account import AccountRegistration
from autotrading.domain.accounts.balance import Balance
from autotrading.domain.accounts.sealed_credentials import SealedCredentials
from autotrading.domain.margin_mode import MarginMode
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.simulated_exchange import SIMULATED
from tests.support.accounts import a_simulated_account
from tests.support.mcp_session import McpSession, body_of
from tests.support.platform import HYPERLIQUID, Platform

TOOL = "create_simulated_account"
CREATION = {"name": "Simulato studio 7", "exchange": SIMULATED, "virtual_balance": "8000"}


@pytest.fixture
def platform() -> Platform:
    platform = Platform()
    platform.offers_simulated_exchange()
    return platform


def account_tool(platform: Platform) -> Tool:
    [tool] = [tool for tool in McpSession(platform).tools_as("anna") if tool.name == TOOL]
    return tool


def test_the_tool_takes_a_name_an_exchange_and_a_virtual_balance_all_required(platform: Platform) -> None:
    tool = account_tool(platform)

    assert tool.input_schema["required"] == ["name", "exchange", "virtual_balance"]
    assert set(tool.input_schema["properties"]) == {"name", "exchange", "virtual_balance"}


def test_the_tool_changes_something_destroys_nothing_and_is_not_idempotent(platform: Platform) -> None:
    annotations = account_tool(platform).annotations

    assert annotations is not None
    assert (annotations.read_only_hint, annotations.destructive_hint, annotations.idempotent_hint) == (
        False,
        False,
        False,
    )


def test_the_description_says_where_the_name_of_the_exchange_is_read(platform: Platform) -> None:
    description = account_tool(platform).description or ""

    assert "conto simulato" in description
    assert "saldo virtuale" in description
    assert "list_accounts" in description


def test_the_account_is_created_in_the_tenant_of_the_token_without_credentials(platform: Platform) -> None:
    result = McpSession(platform).call_as("anna", TOOL, CREATION)

    [created] = platform.accounts_of("anna")
    assert result.structured_content == {
        "id": str(created.id.value),
        "name": "Simulato studio 7",
        "exchange": SIMULATED,
        "balance": "8000",
        "currency": "USDC",
    }
    assert created.credentials == SealedCredentials.none()
    assert created.expiry is None
    assert platform.accounts_of("bruno") == []


def test_an_error_of_the_project_is_an_error_result_and_creates_nothing(platform: Platform) -> None:
    result = McpSession(platform).call_as("anna", TOOL, CREATION | {"exchange": "Inesistente"})

    assert result.is_error
    assert (body_of(result)["status"], body_of(result)["detail"]) == (422, "exchange non supportato")
    assert platform.accounts_of("anna") == []


def test_an_exchange_that_moves_funds_answers_that_it_holds_no_virtual_balance(platform: Platform) -> None:
    result = McpSession(platform).call_as("anna", TOOL, CREATION | {"exchange": HYPERLIQUID})

    assert result.is_error
    assert (body_of(result)["status"], body_of(result)["detail"]) == (409, "questo exchange non ha un saldo virtuale")
    assert platform.accounts_of("anna") == []


def test_a_call_without_the_virtual_balance_never_reaches_the_use_case(platform: Platform) -> None:
    result = McpSession(platform).call_as("anna", TOOL, {"name": "Simulato studio 7", "exchange": SIMULATED})

    assert result.is_error
    assert platform.accounts_of("anna") == []


def test_the_view_gives_the_account_and_its_starting_balance_as_text() -> None:
    account = a_simulated_account(TenantId.new(), "Simulato studio 7")

    view = SimulatedAccountView.of(AccountRegistration(account, Balance(Decimal("8000.50"), "USDC")))

    assert view == SimulatedAccountView(str(account.id.value), "Simulato studio 7", SIMULATED, "8000.50", "USDC")


MARGIN_TOOL = "set_account_margin_mode"


def test_the_margin_tool_takes_an_account_and_one_of_the_two_modes(platform: Platform) -> None:
    [tool] = [tool for tool in McpSession(platform).tools_as("anna") if tool.name == MARGIN_TOOL]

    assert tool.input_schema["required"] == ["account_id", "margin_mode"]
    assert tool.input_schema["properties"]["margin_mode"]["enum"] == ["isolated", "cross"]
    assert tool.annotations is not None
    assert (tool.annotations.read_only_hint, tool.annotations.idempotent_hint) == (False, True)


def test_the_margin_of_an_account_is_chosen_for_the_tenant_of_the_token(platform: Platform) -> None:
    session = McpSession(platform)
    account_id = body_of(session.call_as("anna", TOOL, CREATION))["id"]

    result = session.call_as("anna", MARGIN_TOOL, {"account_id": account_id, "margin_mode": "cross"})

    assert result.structured_content == {"id": account_id, "margin_mode": "cross"}
    assert platform.accounts_of("anna")[0].margin_mode is MarginMode.CROSS


def test_the_margin_of_an_account_of_another_user_is_not_found(platform: Platform) -> None:
    session = McpSession(platform)
    account_id = body_of(session.call_as("anna", TOOL, CREATION))["id"]

    result = session.call_as("bruno", MARGIN_TOOL, {"account_id": account_id, "margin_mode": "cross"})

    assert result.is_error
    assert body_of(result)["status"] == 404
    assert platform.accounts_of("anna")[0].margin_mode is MarginMode.ISOLATED

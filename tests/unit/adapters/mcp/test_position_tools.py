"""The position tool closes a position of an account of the tenant of the token with the use case of the API, on behalf
of the person of the token (ADR strumenti-mcp-per-conti-operazioni-fonti-e-chiusura)."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from mcp.types import Tool

from autotrading.adapters.inbound.mcp.position_views import OrderOutcomeView
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.order import OrderOrigin, OrderStatus
from autotrading.domain.orders.order_outcome import OrderOutcome
from autotrading.domain.orders.rejection import RejectionReason
from autotrading.domain.orders.trading_access import TradingAccess
from tests.support.api_session import ApiSession
from tests.support.json_values import json_text
from tests.support.mcp_session import McpSession, body_of
from tests.support.platform import HYPERLIQUID, Platform, registration
from tests.support.simulated_exchange_steps import book_of, open_long, register_simulated

TOOL = "close_position"
EXECUTED_AT = datetime(2026, 11, 12, 12, 0, tzinfo=UTC)
LONG_BTC = HeldPosition("BTC", Direction.LONG, Decimal("0.0002"), 2, Decimal(100))
REFUSAL = "Insufficient margin to place order. asset=0"


@pytest.fixture
def platform() -> Platform:
    platform = Platform()
    platform.offers_simulated_exchange()
    register_simulated(platform, "anna", Decimal(8000))
    return platform


def closing_of(platform: Platform) -> dict[str, object]:
    [account] = platform.accounts_of("anna")
    return {"account_id": str(account.id.value), "coin": "BTC"}


def position_tool(platform: Platform) -> Tool:
    [tool] = [tool for tool in McpSession(platform).tools_as("anna") if tool.name == TOOL]
    return tool


def test_the_tool_takes_an_account_and_a_coin_both_required_and_an_optional_percentage(platform: Platform) -> None:
    tool = position_tool(platform)

    assert tool.input_schema["required"] == ["account_id", "coin"]
    assert set(tool.input_schema["properties"]) == {"account_id", "coin", "percent"}


def test_the_tool_closes_the_percentage_of_the_position_asked(platform: Platform) -> None:
    # R5.4.1, ADR chiusura-parziale-in-percentuale: the same manual close of the API, of a part of the position.
    open_long(platform, "anna")

    result = McpSession(platform).call_as("anna", TOOL, closing_of(platform) | {"percent": 50})

    assert not result.is_error, body_of(result)
    assert Decimal(json_text(body_of(result)["filled_size"])) == Decimal("0.001")
    position = book_of(platform, "anna").account.position_of("BTC")
    assert position is not None
    assert position.size == Decimal("0.001")


def test_a_percentage_outside_1_to_100_is_the_error_of_the_api(platform: Platform) -> None:
    open_long(platform, "anna")

    result = McpSession(platform).call_as("anna", TOOL, closing_of(platform) | {"percent": 150})

    assert result.is_error
    assert (body_of(result)["status"], body_of(result)["detail"]) == (400, "percentuale di chiusura da 1 a 100")


def test_the_tool_changes_something_is_destructive_and_is_not_idempotent(platform: Platform) -> None:
    annotations = position_tool(platform).annotations

    assert annotations is not None
    assert (annotations.read_only_hint, annotations.destructive_hint, annotations.idempotent_hint) == (
        False,
        True,
        False,
    )


def test_the_description_says_it_closes_at_market_and_opens_nothing(platform: Platform) -> None:
    description = position_tool(platform).description or ""

    assert "Chiude a mercato" in description
    assert "esito" in description


def test_the_position_is_closed_for_the_person_of_the_token_and_the_outcome_is_the_answer(platform: Platform) -> None:
    open_long(platform, "anna")

    result = McpSession(platform).call_as("anna", TOOL, closing_of(platform))

    assert not result.is_error, body_of(result)
    [order] = platform.orders_of(platform.tenant_of("anna")).orders
    outcome = body_of(result)
    assert (outcome["order_id"], outcome["status"], outcome["coin"]) == (str(order.id.value), "eseguito", "BTC")
    assert outcome["filled_size"] == "0.002"
    execution = order.execution
    assert execution is not None
    assert (outcome["average_price"], outcome["fee"]) == (str(execution.average_price), str(execution.fee))
    assert outcome["realized_pnl"] == str(execution.realized_pnl)
    assert json_text(outcome["executed_at"]).endswith("Z")
    assert (outcome["reason"], outcome["exchange_message"]) == (None, None)
    assert (order.request.source.origin, order.request.source.user_id) == (
        OrderOrigin.MANUAL,
        platform.user_id_of("anna").value,
    )
    assert book_of(platform, "anna").account.position_of("BTC") is None


def test_a_closing_the_exchange_refuses_is_an_outcome_with_reason_and_message(platform: Platform) -> None:
    credentials = platform.accepted_credentials()
    platform.register_account("anna", registration("vero", HYPERLIQUID, credentials))
    platform.order_exchange.hold(TradingAccess(HYPERLIQUID, credentials.values), LONG_BTC)
    platform.order_exchange.rejection = REFUSAL
    account_id = str(platform.account_named("anna", "vero").id.value)

    result = McpSession(platform).call_as("anna", TOOL, {"account_id": account_id, "coin": "BTC"})

    assert not result.is_error, body_of(result)
    [order] = platform.orders_of(platform.tenant_of("anna")).orders
    assert body_of(result) == {
        "order_id": str(order.id.value),
        "status": "rifiutato",
        "coin": "BTC",
        "filled_size": None,
        "average_price": None,
        "fee": None,
        "realized_pnl": None,
        "executed_at": None,
        "reason": "margine insufficiente",
        "exchange_message": REFUSAL,
        "whole_position": True,
    }


def test_without_a_position_the_closing_is_the_error_of_the_api_and_sends_nothing(platform: Platform) -> None:
    arguments = closing_of(platform) | {"coin": "ETH"}

    result = McpSession(platform).call_as("anna", TOOL, arguments)

    shown = ApiSession(platform).post_as("anna", f"/accounts/{arguments['account_id']}/positions/ETH/close")
    assert result.is_error
    assert (body_of(result)["status"], body_of(result)["detail"]) == (shown.status_code, shown.json()["detail"])
    assert (shown.status_code, shown.json()["detail"]) == (409, "nessuna posizione aperta su ETH")
    assert platform.orders_of(platform.tenant_of("anna")).orders == []


def test_a_position_of_an_account_of_another_tenant_is_not_found_and_stays_open(platform: Platform) -> None:
    open_long(platform, "anna")

    result = McpSession(platform).call_as("bruno", TOOL, closing_of(platform))

    assert result.is_error
    assert body_of(result)["status"] == 404
    assert book_of(platform, "anna").account.position_of("BTC") is not None


def test_the_view_gives_the_amounts_as_text_and_the_instant_in_utc() -> None:
    order_id = uuid4()
    outcome = OrderOutcome(
        order_id,
        OrderStatus.FILLED,
        "BTC",
        Decimal("0.0020"),
        Decimal("100.50"),
        Decimal("0.10"),
        Decimal("-3.00"),
        EXECUTED_AT,
    )

    assert OrderOutcomeView.of(outcome) == OrderOutcomeView(
        str(order_id), "eseguito", "BTC", "0.0020", "100.50", "0.10", "-3.00", "2026-11-12T12:00:00Z", None, None
    )


def test_the_view_of_a_refusal_gives_the_reason_and_the_words_of_the_exchange() -> None:
    order_id = uuid4()
    outcome = OrderOutcome(
        order_id, OrderStatus.REJECTED, "ETH", reason=RejectionReason.OTHER, exchange_message="no position"
    )

    assert OrderOutcomeView.of(outcome) == OrderOutcomeView(
        str(order_id), "rifiutato", "ETH", None, None, None, None, None, "rifiuto dell'exchange", "no position"
    )

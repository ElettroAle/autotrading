"""The notification tool runs the use case of the message of an agent for the tenant of the token (ADR
strumento-mcp-per-la-notifica-di-un-agente)."""

import pytest
from mcp.types import Tool

from autotrading.adapters.inbound.mcp.notification_views import NotificationSentView
from autotrading.application.notifications.send_agent_message import AgentMessageSent
from autotrading.domain.notifications.agent_message_limit import AgentMessageLimit
from autotrading.domain.notifications.linked_chat import LinkedChat
from autotrading.domain.notifications.notification_channel import NotificationChannel
from autotrading.domain.notifications.notification_event import NotificationEvent
from tests.support.mcp_session import McpSession, body_of
from tests.support.notifications import chat_named
from tests.support.platform import Platform

TOOL = "send_notification"


@pytest.fixture
def platform() -> Platform:
    return Platform()


def notification_tool(platform: Platform) -> Tool:
    [tool] = [tool for tool in McpSession(platform).tools_as("anna") if tool.name == TOOL]
    return tool


def test_the_tool_takes_a_title_and_a_text(platform: Platform) -> None:
    tool = notification_tool(platform)

    assert tool.input_schema["required"] == ["title", "text"]
    assert set(tool.input_schema["properties"]) == {"title", "text"}


def test_the_tool_changes_something_destroys_nothing_and_is_not_idempotent(platform: Platform) -> None:
    annotations = notification_tool(platform).annotations

    assert annotations is not None
    assert (annotations.read_only_hint, annotations.destructive_hint, annotations.idempotent_hint) == (
        False,
        False,
        False,
    )


def test_the_description_says_the_notification_stays_in_the_bell_without_channels(platform: Platform) -> None:
    description = notification_tool(platform).description or ""

    assert "messaggi di un agente" in description
    assert "campanella" in description


def test_the_notification_goes_to_the_bell_of_the_tenant_of_the_token(platform: Platform) -> None:
    result = McpSession(platform).call_as("anna", TOOL, {"title": "Controllo", "text": "Tutto bene"})

    assert body_of(result) == {"channels": []}
    [kept] = platform.inbox[platform.tenant_of("anna")]
    assert (kept.event, kept.title, kept.text) == (
        NotificationEvent.AGENT_MESSAGE,
        "Messaggio di un agente: Controllo",
        "Tutto bene",
    )


def test_the_answer_names_the_channels_the_message_is_queued_on(platform: Platform) -> None:
    tenant_id = platform.tenant_of("anna")
    platform.chats[tenant_id] = LinkedChat(tenant_id, chat_named("anna"))

    result = McpSession(platform).call_as("anna", TOOL, {"title": "Controllo", "text": "Tutto bene"})

    assert result.structured_content == {"channels": ["chat"]}


def test_an_error_of_the_project_is_an_error_result_with_its_details(platform: Platform) -> None:
    result = McpSession(platform).call_as("anna", TOOL, {"title": "", "text": "Tutto bene"})

    assert result.is_error
    assert body_of(result) == {
        "type": "about:blank",
        "title": "Bad Request",
        "status": 400,
        "detail": "title deve avere da 1 a 100 caratteri",
        "field": "title",
        "minimum": 1,
        "maximum": 100,
    }


def test_the_hourly_maximum_is_an_error_result_with_the_maximum(platform: Platform) -> None:
    platform.agent_message_limit = AgentMessageLimit(1)
    session = McpSession(platform)
    session.call_as("anna", TOOL, {"title": "Primo", "text": "Tutto bene"})

    result = session.call_as("anna", TOOL, {"title": "Secondo", "text": "Tutto bene"})

    assert result.is_error
    assert (body_of(result)["status"], body_of(result)["maximum"]) == (429, 1)


def test_the_view_names_the_channels_as_the_domain_names_them_in_their_order() -> None:
    sent = AgentMessageSent((NotificationChannel.TELEGRAM, NotificationChannel.EMAIL))

    assert NotificationSentView.of(sent) == NotificationSentView(["chat", "email"])

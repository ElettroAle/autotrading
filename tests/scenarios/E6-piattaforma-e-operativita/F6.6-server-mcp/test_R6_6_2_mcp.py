"""R6.6.2: an agent with the MCP access of the user sends them a notification, reached by the client of the SDK over
Streamable HTTP, on the use cases of the API built with the fake adapters: the bell of the tenant keeps it and the
outbox queues it for the channels chosen for the messages of an agent (ADR
messaggio-di-un-agente-come-tipo-di-evento-del-conto, ADR strumento-mcp-per-la-notifica-di-un-agente).
"""

from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

import httpx2
import pytest
from mcp.types import CallToolResult
from pytest_bdd import given, parsers, scenarios, then, when

from autotrading.application.notifications.choose_notification_channel import ChooseNotificationChannelCommand
from autotrading.application.notifications.set_notification_email import SetNotificationEmailCommand
from autotrading.domain.notifications.agent_message import AgentMessage
from autotrading.domain.notifications.agent_message_limit import AgentMessageLimit
from autotrading.domain.notifications.inbox_notification import InboxNotification
from autotrading.domain.notifications.linked_chat import LinkedChat
from autotrading.domain.notifications.notification import Notification
from autotrading.domain.notifications.notification_channel import NotificationChannel
from autotrading.domain.notifications.notification_event import NotificationEvent
from autotrading.domain.notifications.outbox_message import CHAT, CHAT_MESSAGE, EMAIL_MESSAGE, TEXT, TO
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.support.directory import Person
from tests.support.mcp_session import McpSession, body_of
from tests.support.notifications import chat_named
from tests.support.platform import Platform
from tests.support.steps import quoted

scenarios(
    "E6-piattaforma-e-operativita/F6.6-server-mcp/R6.6.2-notifica-all-utente-da-un-agente-via-mcp/mcp/"
    "R6.6.2-notifica-all-utente-da-un-agente-via-mcp.feature"
)

TOOL = "send_notification"
TITLE = "Controllo"
TEXT_OF_THE_AGENT = "Tutto bene"
HEADER = "Messaggio di un agente"
# The words of the scenarios for the channels of the answer: none, or their names as the tool gives them.
NO_CHANNEL_WORD = "nessuno"
A_CALL = {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": TOOL, "arguments": {}}}


@dataclass
class Session:
    """The platform of the users, the MCP server in front of it, what the bells and the outbox held before the call and
    what the tool answered."""

    platform: Platform = field(default_factory=Platform)
    title: str = TITLE
    text: str = TEXT_OF_THE_AGENT
    result: CallToolResult | None = None
    bells_before: dict[TenantId, list[InboxNotification]] = field(default_factory=dict)
    queued_before: int = 0
    refusal: httpx2.Response | None = None

    def __post_init__(self) -> None:
        self.mcp = McpSession(self.platform)

    def send_as(self, user: str, title: str, text: str) -> None:
        self.title, self.text = title, text
        self.bells_before = {tenant: list(kept) for tenant, kept in self.platform.inbox.items()}
        self.queued_before = len(self.platform.outbox.messages)
        self.result = self.mcp.call_as(user, TOOL, {"title": title, "text": text})

    def bell_of(self, user: str) -> list[InboxNotification]:
        return self.platform.inbox.get(self.platform.tenant_of(user), [])

    def bell_before(self, user: str) -> list[InboxNotification]:
        return self.bells_before.get(self.platform.tenant_of(user), [])

    def queued_for_chat_of(self, user: str) -> list[str]:
        chat = chat_named(user).value
        return [
            str(message.payload[TEXT])
            for message in self.platform.outbox.messages
            if message.integration == CHAT_MESSAGE and message.payload[CHAT] == chat
        ]

    def body(self) -> dict[str, Any]:
        assert self.result is not None
        assert not self.result.is_error, body_of(self.result)
        return body_of(self.result)

    def problem(self) -> dict[str, Any]:
        assert self.result is not None
        assert self.result.is_error, body_of(self.result)
        return body_of(self.result)


@pytest.fixture
def session() -> Session:
    return Session()


def link_chat(session: Session, user: str) -> None:
    tenant_id = session.platform.tenant_of(user)
    session.platform.chats[tenant_id] = LinkedChat(tenant_id, chat_named(user))


def choose(session: Session, user: str, event: str, channels: frozenset[NotificationChannel]) -> None:
    command = ChooseNotificationChannelCommand(NotificationEvent(event), channels)
    session.platform.use_cases_of(user).choose_notification_channel.execute(command)


def agent_messages_received(session: Session, user: str, minutes_ago: list[int]) -> None:
    """The messages of an agent the bell of the user kept at those minutes before now."""
    tenant_id = session.platform.tenant_of(user)
    notification = Notification.agent_message(AgentMessage(TITLE, TEXT_OF_THE_AGENT))
    kept = [
        InboxNotification.of(tenant_id, notification, session.platform.now - timedelta(minutes=minutes))
        for minutes in minutes_ago
    ]
    session.platform.inbox[tenant_id] = [*session.platform.inbox.get(tenant_id, []), *kept]


# Given


@given(quoted('che l\'utente "{user}" ha il ruolo Utente e una chat collegata'))
def user_with_chat(session: Session, user: str) -> None:
    session.mcp.token_of(user)
    link_chat(session, user)


@given(quoted('che "{user}" non ha cambiato i canali del tipo di evento "{event}"'))
def channels_unchanged(session: Session, user: str, event: str) -> None:
    preferences = session.platform.use_cases_of(user).get_notification_channels.execute()
    [general] = [each for each in preferences.events if each.event == NotificationEvent(event)]

    assert general.channels == frozenset({NotificationChannel.TELEGRAM})


@given(quoted('che l\'utente "{user}" ha una chat collegata'))
def other_user_with_chat(session: Session, user: str) -> None:
    link_chat(session, user)


@given(quoted('che "{user}" ha scelto il solo canale "{channel}" per il tipo di evento "{event}"'))
def only_channel_chosen(session: Session, user: str, channel: str, event: str) -> None:
    choose(session, user, event, frozenset({NotificationChannel(channel)}))


@given(quoted('che "{user}" ha scelto nessun canale per il tipo di evento "{event}"'))
def no_channel_chosen(session: Session, user: str, event: str) -> None:
    choose(session, user, event, frozenset())


@given(quoted('che "{user}" ha un indirizzo delle notifiche e un server di posta'))
def address_and_mail_server(session: Session, user: str) -> None:
    address = f"{user}@example.com"
    session.platform.use_cases_of(user).set_notification_email.execute(SetNotificationEmailCommand(address))
    session.platform.mail_servers.configure(session.platform.tenant_of(user), address)


@given(parsers.parse("che il massimo orario dei messaggi di un agente è {maximum:d}"))
def hourly_maximum(session: Session, maximum: int) -> None:
    session.platform.agent_message_limit = AgentMessageLimit(maximum)


@given(quoted('che nell\'ultima ora "{user}" ha ricevuto {count} messaggi di un agente'))
def messages_in_the_last_hour(session: Session, user: str, count: str) -> None:
    agent_messages_received(session, user, list(range(1, int(count) + 1)))


@given(quoted('che "{user}" ha ricevuto {count} messaggi di un agente, il più vecchio {oldest} minuti fa'))
def messages_with_the_oldest_out_of_the_hour(session: Session, user: str, count: str, oldest: str) -> None:
    agent_messages_received(session, user, [int(oldest), *range(1, int(count))])


# When


@when(quoted('un agente con l\'accesso MCP di "{user}" chiama "{tool}" con titolo "{title}" e testo "{text}"'))
def agent_sends(session: Session, user: str, tool: str, title: str, text: str) -> None:
    assert tool == TOOL
    session.send_as(user, title, text)


@when(quoted('un agente con l\'accesso MCP di "{user}" chiama "{tool}"'))
def agent_sends_a_notification(session: Session, user: str, tool: str) -> None:
    assert tool == TOOL
    session.send_as(user, TITLE, TEXT_OF_THE_AGENT)


@when(
    quoted(
        'un agente con l\'accesso MCP di "{user}" chiama "{tool}" con titolo di {title} caratteri e testo di {text} '
        "caratteri"
    )
)
def agent_sends_sized(session: Session, user: str, tool: str, title: str, text: str) -> None:
    assert tool == TOOL
    session.send_as(user, "t" * int(title), "x" * int(text))


@when(quoted('un agente con l\'accesso MCP di "{user}" chiama "{tool}" con testo "{text}"'))
def agent_sends_text(session: Session, user: str, tool: str, text: str) -> None:
    assert tool == TOOL
    session.send_as(user, TITLE, text)


@when(quoted('un agente con un token senza il ruolo Utente chiama "{tool}"'))
def agent_without_role(session: Session, tool: str) -> None:
    assert tool == TOOL
    token = session.mcp.identity_provider.token_for(Person("ospite"))
    call = {**A_CALL, "params": {"name": tool, "arguments": {"title": TITLE, "text": TEXT_OF_THE_AGENT}}}
    session.refusal = session.mcp.post("/mcp", call, {"Authorization": f"Bearer {token}"})


# Then


@then(quoted('la campanella di "{user}" contiene una notifica del tipo "{event}" con quel titolo e quel testo'))
def bell_holds_the_message(session: Session, user: str, event: str) -> None:
    [kept] = session.bell_of(user)

    assert kept.event is NotificationEvent(event)
    assert kept.title == f"{HEADER}: {session.title}"
    assert kept.text == session.text


@then(quoted('un messaggio per la chat di "{user}" è nella coda di uscita'))
def queued_for_the_chat(session: Session, user: str) -> None:
    assert len(session.queued_for_chat_of(user)) == 1


@then(quoted('il messaggio comincia con l\'intestazione "{header}"'))
def message_starts_with_the_header(session: Session, header: str) -> None:
    [message] = session.queued_for_chat_of("anna")
    icon, heading = message.split(" ", 1)

    assert icon == NotificationEvent.AGENT_MESSAGE.icon
    assert heading.startswith(f"{header}: {session.title}")


@then(quoted('lo strumento risponde con i canali "{channels}"'))
def answered_with_the_channels(session: Session, channels: str) -> None:
    assert session.body()["channels"] == channels.split(", ")


@then(quoted('nessun messaggio per "{user}" è nella coda di uscita'))
def nothing_queued_for(session: Session, user: str) -> None:
    tenant_id = session.platform.tenant_of(user)

    assert [message for message in session.platform.outbox.messages if message.tenant_id == tenant_id] == []


@then(quoted('la campanella di "{user}" non cambia'))
def bell_unchanged(session: Session, user: str) -> None:
    assert session.bell_of(user) == session.bell_before(user)


@then(quoted('un messaggio per l\'indirizzo di "{user}" è nella coda di uscita'))
def queued_for_the_address(session: Session, user: str) -> None:
    emails = [
        message
        for message in session.platform.outbox.messages
        if message.integration == EMAIL_MESSAGE and message.payload[TO] == f"{user}@example.com"
    ]

    assert len(emails) == 1


@then(quoted('nessun messaggio per la chat di "{user}" è nella coda di uscita'))
def nothing_queued_for_the_chat(session: Session, user: str) -> None:
    assert session.queued_for_chat_of(user) == []


@then(quoted('la campanella di "{user}" contiene la notifica'))
def bell_holds_the_notification(session: Session, user: str) -> None:
    [kept] = session.bell_of(user)

    assert kept.event is NotificationEvent.AGENT_MESSAGE


@then("lo strumento risponde con nessun canale")
def answered_without_channels(session: Session) -> None:
    assert session.body()["channels"] == []


@then(quoted('lo strumento risponde con un errore 400 che nomina il campo "{name}" e i suoi limiti'))
def refused_naming_the_field(session: Session, name: str) -> None:
    problem = session.problem()
    limits = {"title": (1, 100), "text": (1, 3000)}

    assert problem["status"] == 400
    assert (problem["field"], problem["minimum"], problem["maximum"]) == (name, *limits[name])


@then("lo strumento risponde con un errore 429 che dice il massimo orario")
def refused_by_the_hourly_maximum(session: Session) -> None:
    problem = session.problem()

    assert problem["status"] == 429
    assert problem["maximum"] == session.platform.agent_message_limit.maximum


@then("nessun messaggio è accodato")
def nothing_queued(session: Session) -> None:
    assert len(session.platform.outbox.messages) == session.queued_before


@then("la notifica è accettata")
def notification_accepted(session: Session) -> None:
    assert session.body()["channels"] == [NotificationChannel.TELEGRAM.value]
    assert len(session.bell_of("anna")) == len(session.bell_before("anna")) + 1


@then(quoted('il messaggio per la chat di "{user}" contiene quel testo alla lettera'))
def text_verbatim(session: Session, user: str) -> None:
    [message] = session.queued_for_chat_of(user)

    assert message.splitlines()[-1] == session.text


@then(parsers.parse("la chiamata è rifiutata con {status:d}"))
def call_refused(session: Session, status: int) -> None:
    assert session.refusal is not None
    assert session.refusal.status_code == status


@then("nessuna notifica è creata")
def no_notification(session: Session) -> None:
    assert all(not kept for kept in session.platform.inbox.values())
    assert session.platform.outbox.messages == []

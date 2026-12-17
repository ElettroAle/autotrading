"""ADR messaggio-di-un-agente-come-tipo-di-evento-del-conto: the message of an agent within its limits and the hourly
maximum, handed to the channels of the tenant, answered with the channels it reaches."""

from datetime import UTC, datetime, timedelta

import pytest

from autotrading.application.notifications.errors import AgentMessagesHourlyLimitReachedError
from autotrading.application.notifications.send_agent_message import (
    AgentMessageHistory,
    AgentMessageSent,
    SendAgentMessageCommand,
    SendAgentMessageUseCase,
    TenantChannels,
)
from autotrading.domain.notifications.agent_message import AgentMessage
from autotrading.domain.notifications.agent_message_limit import AgentMessageLimit
from autotrading.domain.notifications.channel_preferences import ChannelPreferences
from autotrading.domain.notifications.chat_id import ChatId
from autotrading.domain.notifications.email_address import EmailAddress
from autotrading.domain.notifications.errors import AgentMessageTextOutOfLimitsError, AgentMessageTitleOutOfLimitsError
from autotrading.domain.notifications.linked_chat import LinkedChat
from autotrading.domain.notifications.notification import Notification
from autotrading.domain.notifications.notification_channel import NotificationChannel
from autotrading.domain.notifications.notification_email import NotificationEmail
from autotrading.domain.notifications.notification_event import NotificationEvent
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.channel_preferences_repository import (
    ChannelPreferencesStore,
    InMemoryChannelPreferencesRepositoryAdapter,
)
from tests.fakes.linked_chat_repository import InMemoryLinkedChatRepositoryAdapter, LinkedChatStore
from tests.fakes.mail_server_repository import InMemoryMailServerRepositoryAdapter
from tests.fakes.notification_email_repository import (
    InMemoryNotificationEmailRepositoryAdapter,
    NotificationEmailStore,
)
from tests.fakes.notification_inbox import InboxStore, InMemoryNotificationInboxAdapter
from tests.fakes.notifier import FakeNotifierAdapter
from tests.support.mail_servers import MailServers

NOW = datetime(2026, 12, 6, 10, 0, tzinfo=UTC)
TELEGRAM, EMAIL = NotificationChannel.TELEGRAM, NotificationChannel.EMAIL
COMMAND = SendAgentMessageCommand("Controllo del 6 dicembre", "Nessuna soglia superata")
DEFAULT_LIMIT = AgentMessageLimit.default()


class Tenant:
    def __init__(self, limit: AgentMessageLimit = DEFAULT_LIMIT) -> None:
        self.tenant_id = TenantId.new()
        self.inbox: InboxStore = {}
        self.preferences: ChannelPreferencesStore = {}
        self.chats: LinkedChatStore = {}
        self.emails: NotificationEmailStore = {}
        self.mail_servers = MailServers()
        self.notifier = FakeNotifierAdapter()
        self.use_case = SendAgentMessageUseCase(
            AgentMessageHistory(InMemoryNotificationInboxAdapter(self.inbox, self.tenant_id), lambda: NOW, limit),
            TenantChannels(
                InMemoryChannelPreferencesRepositoryAdapter(self.preferences, self.tenant_id),
                InMemoryLinkedChatRepositoryAdapter(self.chats, self.tenant_id),
                InMemoryNotificationEmailRepositoryAdapter(self.emails, self.tenant_id),
                InMemoryMailServerRepositoryAdapter(self.mail_servers.store, self.tenant_id),
            ),
            self.notifier,
        )

    def link_chat(self) -> None:
        self.chats[self.tenant_id] = LinkedChat(self.tenant_id, ChatId(42))

    def indicate_email(self, *, with_server: bool) -> None:
        self.emails[self.tenant_id] = NotificationEmail(self.tenant_id, EmailAddress("anna@example.com"))
        if with_server:
            self.mail_servers.configure(self.tenant_id, "anna@example.com")

    def choose(self, *channels: NotificationChannel) -> None:
        preferences = ChannelPreferences.of(self.tenant_id).choosing(
            NotificationEvent.AGENT_MESSAGE, frozenset(channels)
        )
        self.preferences[self.tenant_id] = preferences

    def received(self, event: NotificationEvent, *minutes_ago: int) -> None:
        bell = InMemoryNotificationInboxAdapter(self.inbox, self.tenant_id)
        notification = (
            Notification.agent_message(AgentMessage("Prima", "Già inviato"))
            if event is NotificationEvent.AGENT_MESSAGE
            else Notification.cycle_failed(self.tenant_id.value, "alfa", "timeout")
        )
        for minutes in minutes_ago:
            bell.add(notification, NOW - timedelta(minutes=minutes))


def test_the_message_is_handed_to_the_channels_of_the_tenant() -> None:
    tenant = Tenant()

    tenant.use_case.execute(COMMAND)

    assert tenant.notifier.notifications == [
        Notification.agent_message(AgentMessage("Controllo del 6 dicembre", "Nessuna soglia superata"))
    ]


def test_the_answer_names_the_linked_chat_by_default() -> None:
    tenant = Tenant()
    tenant.link_chat()

    assert tenant.use_case.execute(COMMAND) == AgentMessageSent((TELEGRAM,))


def test_the_answer_names_every_chosen_channel_that_reaches_the_tenant_in_order() -> None:
    tenant = Tenant()
    tenant.link_chat()
    tenant.indicate_email(with_server=True)
    tenant.choose(EMAIL, TELEGRAM)

    assert tenant.use_case.execute(COMMAND) == AgentMessageSent((TELEGRAM, EMAIL))


def test_a_chosen_channel_missing_its_link_is_not_in_the_answer() -> None:
    tenant = Tenant()
    tenant.indicate_email(with_server=False)
    tenant.choose(EMAIL, TELEGRAM)

    assert tenant.use_case.execute(COMMAND) == AgentMessageSent(())


def test_without_a_chosen_channel_the_message_stays_in_the_bell_and_the_answer_names_none() -> None:
    tenant = Tenant()
    tenant.link_chat()
    tenant.choose()

    assert tenant.use_case.execute(COMMAND) == AgentMessageSent(())
    assert len(tenant.notifier.notifications) == 1


@pytest.mark.parametrize(
    ("command", "refusal"),
    [
        (SendAgentMessageCommand("", "Nessuna soglia superata"), AgentMessageTitleOutOfLimitsError),
        (SendAgentMessageCommand("Controllo", "x" * 3001), AgentMessageTextOutOfLimitsError),
    ],
)
def test_a_message_out_of_its_limits_is_refused_before_anything_else(
    command: SendAgentMessageCommand, refusal: type[Exception]
) -> None:
    tenant = Tenant(AgentMessageLimit(1))
    tenant.received(NotificationEvent.AGENT_MESSAGE, 1)

    with pytest.raises(refusal):
        tenant.use_case.execute(command)

    assert tenant.notifier.notifications == []


def test_the_hourly_maximum_reached_refuses_the_message_with_the_maximum() -> None:
    tenant = Tenant(AgentMessageLimit(3))
    tenant.received(NotificationEvent.AGENT_MESSAGE, 1, 30, 59)

    with pytest.raises(AgentMessagesHourlyLimitReachedError) as refusal:
        tenant.use_case.execute(COMMAND)

    assert (refusal.value.status_code, refusal.value.details) == (429, {"maximum": 3})
    assert tenant.notifier.notifications == []


def test_the_messages_older_than_an_hour_do_not_count() -> None:
    tenant = Tenant(AgentMessageLimit(3))
    tenant.received(NotificationEvent.AGENT_MESSAGE, 1, 30, 60, 61)

    tenant.use_case.execute(COMMAND)

    assert len(tenant.notifier.notifications) == 1


def test_the_other_notifications_of_the_tenant_do_not_count() -> None:
    tenant = Tenant(AgentMessageLimit(1))
    tenant.received(NotificationEvent.CYCLE_FAILED, 1, 2, 3)

    tenant.use_case.execute(COMMAND)

    assert len(tenant.notifier.notifications) == 1


def test_the_refusal_says_the_hourly_maximum() -> None:
    assert str(AgentMessagesHourlyLimitReachedError(10)) == "raggiunto il massimo di 10 messaggi di un agente in un'ora"

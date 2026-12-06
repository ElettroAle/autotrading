from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from autotrading.application.notifications.errors import AgentMessagesHourlyLimitReachedError
from autotrading.application.notifications.ports import (
    ChannelPreferencesRepositoryPort,
    LinkedChatRepositoryPort,
    MailServerRepositoryPort,
    NotificationEmailRepositoryPort,
    NotificationInboxPort,
    NotifierPort,
)
from autotrading.domain.notifications.agent_message import AgentMessage
from autotrading.domain.notifications.agent_message_limit import AgentMessageLimit
from autotrading.domain.notifications.notification import Notification
from autotrading.domain.notifications.notification_channel import NotificationChannel, reachable_of
from autotrading.domain.notifications.notification_event import NotificationEvent


@dataclass(frozen=True, slots=True)
class SendAgentMessageCommand:
    title: str
    text: str


@dataclass(frozen=True, slots=True)
class AgentMessageSent:
    """The channels the message is queued on, in the order of the channels; none when it stays in the bell alone."""

    channels: tuple[NotificationChannel, ...]


@dataclass(frozen=True, slots=True)
class AgentMessageHistory:
    """The bell the messages of an agent are counted in, the clock of the hour and the maximum of the installation."""

    inbox: NotificationInboxPort
    clock: Callable[[], datetime]
    limit: AgentMessageLimit


@dataclass(frozen=True, slots=True)
class TenantChannels:
    """The channels the tenant chose for each type of event and what reaches it on each of them."""

    preferences: ChannelPreferencesRepositoryPort
    chats: LinkedChatRepositoryPort
    emails: NotificationEmailRepositoryPort
    mail_servers: MailServerRepositoryPort


class SendAgentMessageUseCase:
    """Tells the user what an external agent wrote, by the road of every notification: the bell, then the channels
    chosen for the messages of an agent (R6.6.2, ADR messaggio-di-un-agente-come-tipo-di-evento-del-conto).

    The limits of title and text hold before anything else; at the hourly maximum nothing is notified. The answer names
    the channels the choices and the links of the tenant reach, by the rule of the domain.
    """

    def __init__(self, history: AgentMessageHistory, channels: TenantChannels, notifier: NotifierPort) -> None:
        self._history = history
        self._channels = channels
        self._notifier = notifier

    def execute(self, command: SendAgentMessageCommand) -> AgentMessageSent:
        message = AgentMessage(command.title, command.text)
        self._ensure_below_hourly_maximum()
        reached = self._reachable_channels()
        self._notifier.execute(Notification.agent_message(message))
        return AgentMessageSent(reached)

    def _ensure_below_hourly_maximum(self) -> None:
        limit = self._history.limit
        since = limit.window_start(self._history.clock())
        if limit.reached_by(self._history.inbox.count_since(NotificationEvent.AGENT_MESSAGE, since)):
            raise AgentMessagesHourlyLimitReachedError(limit.maximum)

    def _reachable_channels(self) -> tuple[NotificationChannel, ...]:
        channels = self._channels
        chosen = channels.preferences.get().channels_for(NotificationEvent.AGENT_MESSAGE, None)
        return reachable_of(
            chosen,
            chat_linked=channels.chats.get() is not None,
            email_indicated=channels.emails.get() is not None,
            mail_server_configured=channels.mail_servers.get() is not None,
        )

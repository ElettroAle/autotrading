"""What the notification tool gives back: the channels the message is queued on, by the names of the domain."""

from dataclasses import dataclass

from autotrading.application.notifications.send_agent_message import AgentMessageSent


@dataclass(frozen=True)
class NotificationSentView:
    """The channels in their order; empty when the notification stays in the bell alone (R6.6.2)."""

    channels: list[str]

    @classmethod
    def of(cls, sent: AgentMessageSent) -> NotificationSentView:
        return cls([channel.value for channel in sent.channels])

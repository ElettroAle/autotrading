from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import ClassVar

from autotrading.domain.notifications.errors import InvalidAgentMessageLimitError

# The hour the messages of an agent are counted in moves with the clock (R6.6.2).
AGENT_MESSAGE_WINDOW = timedelta(minutes=60)


@dataclass(frozen=True, slots=True)
class AgentMessageLimit:
    """How many messages of an agent a tenant receives at most in an hour that moves with the clock: a setting of the
    installation, ten unless it declares another (R6.6.2).
    """

    DEFAULT: ClassVar[int] = 10

    maximum: int

    def __post_init__(self) -> None:
        if self.maximum < 1:
            raise InvalidAgentMessageLimitError(self.maximum)

    @classmethod
    def default(cls) -> AgentMessageLimit:
        return cls(cls.DEFAULT)

    def window_start(self, now: datetime) -> datetime:
        """The instant after which the messages count toward the maximum."""
        return now - AGENT_MESSAGE_WINDOW

    def reached_by(self, sent: int) -> bool:
        return sent >= self.maximum

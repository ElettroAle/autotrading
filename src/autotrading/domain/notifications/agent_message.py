from dataclasses import dataclass

from autotrading.domain.notifications.errors import AgentMessageTextOutOfLimitsError, AgentMessageTitleOutOfLimitsError

# The limits of what an agent writes to the user (R6.6.2).
TITLE_MINIMUM = 1
TITLE_MAXIMUM = 100
TEXT_MINIMUM = 1
TEXT_MAXIMUM = 3000


@dataclass(frozen=True, slots=True)
class AgentMessage:
    """What an external agent writes to the user: a title and a plain text, kept as written, which no channel interprets
    (R6.6.2). A title or a text of spaces alone is empty.
    """

    title: str
    text: str

    def __post_init__(self) -> None:
        if not _within(self.title, TITLE_MINIMUM, TITLE_MAXIMUM):
            raise AgentMessageTitleOutOfLimitsError(TITLE_MINIMUM, TITLE_MAXIMUM)
        if not _within(self.text, TEXT_MINIMUM, TEXT_MAXIMUM):
            raise AgentMessageTextOutOfLimitsError(TEXT_MINIMUM, TEXT_MAXIMUM)


def _within(written: str, minimum: int, maximum: int) -> bool:
    return bool(written.strip()) and minimum <= len(written) <= maximum

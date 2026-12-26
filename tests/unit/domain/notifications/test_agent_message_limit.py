from datetime import UTC, datetime, timedelta

import pytest

from autotrading.domain.notifications.agent_message_limit import AgentMessageLimit
from autotrading.domain.notifications.errors import InvalidAgentMessageLimitError

NOW = datetime(2026, 12, 6, 10, 0, tzinfo=UTC)


def test_ten_messages_an_hour_by_default() -> None:
    assert AgentMessageLimit.default() == AgentMessageLimit(10)
    assert AgentMessageLimit.DEFAULT == 10


@pytest.mark.parametrize("maximum", [0, -1])
def test_a_maximum_below_one_is_refused(maximum: int) -> None:
    with pytest.raises(InvalidAgentMessageLimitError) as refusal:
        AgentMessageLimit(maximum)

    assert refusal.value.details == {"maximum": maximum}


def test_the_hour_is_the_sixty_minutes_before_now() -> None:
    assert AgentMessageLimit(10).window_start(NOW) == NOW - timedelta(minutes=60)


@pytest.mark.parametrize(("sent", "reached"), [(0, False), (9, False), (10, True), (11, True)])
def test_the_maximum_is_reached_by_as_many_messages_as_it_admits(sent: int, reached: bool) -> None:
    assert AgentMessageLimit(10).reached_by(sent) is reached

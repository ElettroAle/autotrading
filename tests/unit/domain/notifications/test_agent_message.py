import pytest

from autotrading.domain.notifications.agent_message import (
    TEXT_MAXIMUM,
    TITLE_MAXIMUM,
    AgentMessage,
)
from autotrading.domain.notifications.errors import AgentMessageTextOutOfLimitsError, AgentMessageTitleOutOfLimitsError


def test_a_message_keeps_its_title_and_its_text_as_they_are() -> None:
    message = AgentMessage("Controllo del 6 dicembre", "<b>grassetto</b>\n[link](http://esempio)")

    assert (message.title, message.text) == ("Controllo del 6 dicembre", "<b>grassetto</b>\n[link](http://esempio)")


@pytest.mark.parametrize(("title", "text"), [("t", "x"), ("t" * TITLE_MAXIMUM, "x" * TEXT_MAXIMUM)])
def test_the_limits_of_title_and_text_are_admitted(title: str, text: str) -> None:
    assert AgentMessage(title, text).title == title


@pytest.mark.parametrize("title", ["", "   ", "t" * (TITLE_MAXIMUM + 1)])
def test_a_title_out_of_its_limits_is_refused_naming_the_field_and_its_limits(title: str) -> None:
    with pytest.raises(AgentMessageTitleOutOfLimitsError) as refusal:
        AgentMessage(title, "x")

    assert refusal.value.status_code == 400
    assert refusal.value.details == {"field": "title", "minimum": 1, "maximum": 100}


@pytest.mark.parametrize("text", ["", "\n\t ", "x" * (TEXT_MAXIMUM + 1)])
def test_a_text_out_of_its_limits_is_refused_naming_the_field_and_its_limits(text: str) -> None:
    with pytest.raises(AgentMessageTextOutOfLimitsError) as refusal:
        AgentMessage("t", text)

    assert refusal.value.status_code == 400
    assert refusal.value.details == {"field": "text", "minimum": 1, "maximum": 3000}


def test_the_title_is_checked_before_the_text() -> None:
    with pytest.raises(AgentMessageTitleOutOfLimitsError):
        AgentMessage("", "")


def test_the_refusal_says_the_field_and_its_limits() -> None:
    assert str(AgentMessageTitleOutOfLimitsError(1, 100)) == "title deve avere da 1 a 100 caratteri"
    assert str(AgentMessageTextOutOfLimitsError(1, 3000)) == "text deve avere da 1 a 3000 caratteri"

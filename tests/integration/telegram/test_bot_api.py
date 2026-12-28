"""The Bot API of Telegram for real, with a made-up token: Telegram refuses it with 401, and every adapter of the bot
turns the refusal into the error of its port or into no answer, with the token in no error and in no log (ADR 0035,
ADR test-di-integrazione-degli-adapter-di-sistemi-esterni). No message reaches anybody.
"""

import logging
from collections.abc import Iterator
from pathlib import Path

import pytest

from autotrading.adapters.configuration.source import ConfigurationSource
from autotrading.adapters.outbound.telegram.composition import telegram_adapters
from autotrading.application.notifications.errors import BotUnreachableError, MessageNotDeliveredError
from autotrading.application.notifications.ports import BotInboxPort, BotStartLinkPort, MessengerPort
from autotrading.domain.notifications.chat_id import ChatId

pytestmark = pytest.mark.integration

# The shape of a token of the Bot API, so Telegram answers 401 and not 404 for a malformed address.
MADE_UP_TOKEN = "123456789:AAHmadeUpTokenOfTheAutotradingTests00000"  # noqa: S105 - refused by Telegram
SOME_CHAT = ChatId(123456789)
REFUSAL = "401 Unauthorized"


@pytest.fixture
def bot(tmp_path: Path) -> tuple[MessengerPort, BotInboxPort, BotStartLinkPort]:
    token_file = tmp_path / "telegram_bot_token"
    token_file.write_text(MADE_UP_TOKEN, encoding="utf-8")
    messenger, inbox, start_link = telegram_adapters(ConfigurationSource({"TELEGRAM_BOT_TOKEN_FILE": str(token_file)}))
    assert inbox is not None
    assert start_link is not None
    return messenger, inbox, start_link


@pytest.fixture
def requests_log(caplog: pytest.LogCaptureFixture) -> Iterator[pytest.LogCaptureFixture]:
    with caplog.at_level(logging.INFO, logger="httpx"):
        yield caplog


def test_a_message_refused_by_telegram_is_a_message_not_delivered_without_the_token(
    bot: tuple[MessengerPort, BotInboxPort, BotStartLinkPort], requests_log: pytest.LogCaptureFixture
) -> None:
    messenger, _, _ = bot

    with pytest.raises(MessageNotDeliveredError) as refused:
        messenger.send(SOME_CHAT, "prova di integrazione")

    assert REFUSAL in requests_log.text
    assert MADE_UP_TOKEN not in requests_log.text
    assert MADE_UP_TOKEN not in f"{refused.value} {refused.value!r} {refused.value.__cause__!r}"


def test_a_poll_refused_by_telegram_is_a_bot_unreachable_without_the_token(
    bot: tuple[MessengerPort, BotInboxPort, BotStartLinkPort], requests_log: pytest.LogCaptureFixture
) -> None:
    _, inbox, _ = bot

    with pytest.raises(BotUnreachableError) as refused:
        inbox.receive()

    assert REFUSAL in requests_log.text
    assert MADE_UP_TOKEN not in requests_log.text
    assert MADE_UP_TOKEN not in f"{refused.value} {refused.value!r} {refused.value.__cause__!r}"


def test_a_bot_refused_by_telegram_has_no_start_link(
    bot: tuple[MessengerPort, BotInboxPort, BotStartLinkPort], requests_log: pytest.LogCaptureFixture
) -> None:
    _, _, start_link = bot

    assert start_link.start_link("codice-di-prova") is None
    assert REFUSAL in requests_log.text
    assert MADE_UP_TOKEN not in requests_log.text

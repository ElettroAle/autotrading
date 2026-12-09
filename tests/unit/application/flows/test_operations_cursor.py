"""The reference of a page of operations has one text, which the API and the MCP server both give and read (ADR
strumenti-mcp-per-conti-operazioni-fonti-e-chiusura)."""

import base64
from datetime import UTC, datetime

import pytest

from autotrading.application.flows.errors import OperationsCursorInvalidError
from autotrading.application.flows.operations_cursor import cursor_of, cursor_text
from autotrading.domain.flows.operations import OperationCursor, OperationSource

NOON = datetime(2026, 11, 12, 12, 0, tzinfo=UTC)


def test_the_cursor_of_a_page_reads_back_as_the_same_operation() -> None:
    cursor = OperationCursor(NOON, OperationSource.FUNDING, 42)

    assert cursor_of(cursor_text(cursor)) == cursor


def test_the_text_of_a_cursor_is_the_instant_the_source_and_the_row_in_url_safe_base64() -> None:
    text = cursor_text(OperationCursor(NOON, OperationSource.FUNDING, 42))

    assert base64.urlsafe_b64decode(text).decode() == "2026-11-12T12:00:00+00:00|1|42"


@pytest.mark.parametrize(
    "text",
    [
        "non-base64!",
        base64.urlsafe_b64encode(b"2026-11-12|x|1").decode(),
        base64.urlsafe_b64encode(b"2026-11-12T12:00:00+00:00|7|1").decode(),
        base64.urlsafe_b64encode(bytes([0xFF, 0xFE])).decode(),
        "YQ==",
    ],
    ids=["not-base64", "not-a-number", "unknown-source", "not-text", "one-part"],
)
def test_a_text_the_platform_did_not_give_is_refused(text: str) -> None:
    with pytest.raises(OperationsCursorInvalidError) as raised:
        cursor_of(text)

    assert str(raised.value) == "pagina delle operazioni non valida"
    assert raised.value.__cause__ is not None

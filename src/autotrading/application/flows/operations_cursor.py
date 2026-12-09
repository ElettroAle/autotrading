"""The reference of a page of operations as the text a client gives back to read the following page: one form for
every adapter that gives it, so that the reference given by one reads on the other (ADR 0074, ADR
strumenti-mcp-per-conti-operazioni-fonti-e-chiusura).
"""

import base64
import binascii
from datetime import datetime

from autotrading.application.flows.errors import OperationsCursorInvalidError
from autotrading.domain.flows.operations import OperationCursor, OperationSource

SEPARATOR = "|"


def cursor_text(cursor: OperationCursor) -> str:
    plain = SEPARATOR.join((cursor.occurred_at.isoformat(), str(int(cursor.source)), str(cursor.row_id)))
    return base64.urlsafe_b64encode(plain.encode()).decode()


def cursor_of(text: str) -> OperationCursor:
    try:
        occurred_at, source, row_id = base64.urlsafe_b64decode(text.encode()).decode().split(SEPARATOR)
        return OperationCursor(datetime.fromisoformat(occurred_at), OperationSource(int(source)), int(row_id))
    except (binascii.Error, UnicodeDecodeError, ValueError) as error:
        raise OperationsCursorInvalidError from error

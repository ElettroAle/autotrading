"""ADR-importi-ai-centesimi-nei-messaggi: an amount of a message is rounded by money_text alone, to the cents from one
unit up and to four significant digits below; number_text does not round. The decimal comma of a message is written
only by domain/italian_text.py, so the rounding holds for every message in Italian.
"""

import ast
import inspect
from pathlib import Path

from autotrading.domain import italian_text
from tests.support.architecture import SOURCE_ROOT

ITALIAN_TEXT = SOURCE_ROOT / "domain" / "italian_text.py"

COMMA_WRITTEN_APART = """
def _pnl_text(pnl):
    return f"PnL {format(pnl, 'f').replace('.', ',')} USDC"
"""
COMMA_FROM_MONEY_TEXT = """
def _pnl_text(pnl):
    return f"PnL {money_text(pnl)} USDC"
"""


def _writes_a_decimal_comma(source: str) -> bool:
    return any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "replace"
        and [argument.value for argument in node.args if isinstance(argument, ast.Constant)] == [".", ","]
        for node in ast.walk(ast.parse(source))
    )


def _modules_writing_a_decimal_comma() -> list[Path]:
    return [
        path for path in sorted(SOURCE_ROOT.rglob("*.py")) if _writes_a_decimal_comma(path.read_text(encoding="utf-8"))
    ]


def test_adr_importi_ai_centesimi_the_decimal_comma_is_written_only_by_italian_text() -> None:
    assert _modules_writing_a_decimal_comma() == [ITALIAN_TEXT]


def test_adr_importi_ai_centesimi_money_text_rounds_and_number_text_does_not() -> None:
    assert "_rounded_for_reading(amount)" in inspect.getsource(italian_text.money_text)
    assert "ROUND_HALF_UP" in inspect.getsource(italian_text._rounded_for_reading)
    assert "quantize" not in inspect.getsource(italian_text.number_text)


def test_adr_importi_ai_centesimi_a_decimal_comma_written_apart_is_found() -> None:
    assert _writes_a_decimal_comma(COMMA_WRITTEN_APART)
    assert not _writes_a_decimal_comma(COMMA_FROM_MONEY_TEXT)

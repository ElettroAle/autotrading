from datetime import date
from decimal import ROUND_HALF_UP, Decimal

CENT_DIGITS = 2
CENT = Decimal("0.01")
SIGNIFICANT_DIGITS_BELOW_ONE = 4
MONTHS = (
    "gennaio",
    "febbraio",
    "marzo",
    "aprile",
    "maggio",
    "giugno",
    "luglio",
    "agosto",
    "settembre",
    "ottobre",
    "novembre",
    "dicembre",
)


def number_text(value: Decimal) -> str:
    """A number as the user reads it in Italian: decimal comma, no trailing zeros, never in exponent form (ADR 0077)."""
    text = format(value.normalize(), "f")
    return "0" if text in {"-0", "0"} else text.replace(".", ",")


def signed_text(value: Decimal, decimals: int) -> str:
    """A number with its sign and a fixed count of decimals, in Italian: +12,4, -5,0 (R7.2.5)."""
    return format(value, f"+.{decimals}f").replace(".", ",")


def money_text(amount: Decimal) -> str:
    """An amount of money in Italian: whole without decimals, otherwise at least the cents (ADR 0077).

    From one unit up it reads rounded to the cents, below one unit to four significant digits, so a computed value
    loses its digits but a small amount never becomes zero: 8353.3205 reads 8353,32, 2.999 reads 3, 0.0123 stays
    0,0123 (ADR importi-ai-centesimi-nei-messaggi).
    """
    rounded = _rounded_for_reading(amount)
    exponent = rounded.as_tuple().exponent
    if not isinstance(exponent, int) or exponent >= 0:
        return number_text(rounded)
    digits = max(-exponent, CENT_DIGITS)
    return format(rounded, f".{digits}f").replace(".", ",")


def _rounded_for_reading(amount: Decimal) -> Decimal:
    if not amount.is_finite():
        return amount
    if abs(amount) >= 1:
        return amount.quantize(CENT, ROUND_HALF_UP).normalize()
    last_significant_place = amount.adjusted() - SIGNIFICANT_DIGITS_BELOW_ONE + 1
    return amount.quantize(Decimal(1).scaleb(last_significant_place), ROUND_HALF_UP).normalize()


def date_text(day: date) -> str:
    """A day as the user reads it in Italian: 1 luglio 2026."""
    return f"{day.day} {MONTHS[day.month - 1]} {day.year}"

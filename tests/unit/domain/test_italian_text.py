from datetime import date
from decimal import Decimal

import pytest

from autotrading.domain.italian_text import date_text, money_text, number_text


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (Decimal("40.00"), "40"),
        (Decimal("0.5"), "0,5"),
        (Decimal("1E+3"), "1000"),
        (Decimal("4.20"), "4,2"),
        (Decimal("-0.00"), "0"),
        (Decimal("0.00016"), "0,00016"),
    ],
)
def test_a_number_reads_with_a_decimal_comma_without_trailing_zeros_nor_exponent(value: Decimal, text: str) -> None:
    assert number_text(value) == text


@pytest.mark.parametrize(
    ("amount", "text"),
    [
        (Decimal(2), "2"),
        (Decimal("1000.00"), "1000"),
        (Decimal("1E+3"), "1000"),
        (Decimal("4.2"), "4,20"),
        (Decimal("150.5"), "150,50"),
        (Decimal("0.04"), "0,04"),
        (Decimal("0.0123"), "0,0123"),
        (Decimal("-7.5"), "-7,50"),
        (Decimal("-0.00"), "0"),
    ],
)
def test_money_reads_whole_or_with_at_least_the_cents(amount: Decimal, text: str) -> None:
    assert money_text(amount) == text


@pytest.mark.parametrize(
    ("amount", "text"),
    [
        (Decimal("8353.32058137512803990000001"), "8353,32"),
        (Decimal("4.2"), "4,20"),
        (Decimal(2), "2"),
        (Decimal("2.999"), "3"),
        (Decimal("2.005"), "2,01"),
        (Decimal("-25.5"), "-25,50"),
        (Decimal("-1.004"), "-1"),
        (Decimal("1E+3"), "1000"),
    ],
)
def test_money_from_one_unit_up_reads_rounded_half_up_to_the_cents(amount: Decimal, text: str) -> None:
    """ADR importi-ai-centesimi-nei-messaggi: the digits of a computation beyond the cents leave the message."""
    assert money_text(amount) == text


@pytest.mark.parametrize(
    ("amount", "text"),
    [
        (Decimal("0.0123"), "0,0123"),
        (Decimal("0.000123456"), "0,0001235"),
        (Decimal("0.5"), "0,50"),
        (Decimal("-0.012345"), "-0,01235"),
        (Decimal("0.99996"), "1"),
        (Decimal(0), "0"),
    ],
)
def test_money_below_one_unit_keeps_at_most_four_significant_digits(amount: Decimal, text: str) -> None:
    """ADR importi-ai-centesimi-nei-messaggi: a small amount stays readable and never becomes zero."""
    assert money_text(amount) == text


def test_money_not_finite_reads_as_it_is() -> None:
    assert money_text(Decimal("Infinity")) == "Infinity"


@pytest.mark.parametrize(
    ("day", "expected"), [(date(2026, 1, 1), "1 gennaio 2026"), (date(2025, 12, 31), "31 dicembre 2025")]
)
def test_a_day_reads_with_the_name_of_its_month(day: date, expected: str) -> None:
    assert date_text(day) == expected

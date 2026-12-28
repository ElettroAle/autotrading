from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum

from autotrading.domain.flows.errors import StrategyParameterOutOfRangeError
from autotrading.domain.italian_text import number_text

# A number, a word among the choices, or nothing for an optional parameter left empty.
type StrategyValue = Decimal | str | None


class ParameterKind(StrEnum):
    """What a parameter of a classic strategy holds: a whole number, a percentage or one word among its choices."""

    WHOLE = "intero"
    PERCENT = "percentuale"
    CHOICE = "scelta"


@dataclass(frozen=True, slots=True)
class StrategyParameter:
    """A parameter of a classic strategy with its group, its info text, its default and the values it admits (R7.1.1).

    A parameter bounded by the leverage of the flow has no maximum of its own: its maximum is the maximum leverage of
    the flow. An optional parameter admits nothing besides its range.
    """

    key: str
    label: str
    group: str
    info: str
    kind: ParameterKind
    default: StrategyValue
    minimum: Decimal | None = None
    maximum: Decimal | None = None
    choices: tuple[str, ...] = ()
    optional: bool = False

    def allowed(self, max_leverage: int) -> str:
        """The values admitted as the panel shows them under the field: «da 0 a 20», «da 0,5% a 50%»."""
        if self.kind is ParameterKind.CHOICE:
            return "uno tra: " + ", ".join(self.choices)
        unit = "%" if self.kind is ParameterKind.PERCENT else ""
        maximum = self.maximum_with(max_leverage)
        text = f"da {_text(self.minimum)}{unit} a {number_text(maximum)}{unit}"
        return f"vuoto o {text}" if self.optional else text

    @property
    def catalog_allowed(self) -> str:
        """The values admitted as the catalog describes them, before the flow has a maximum leverage."""
        if self.kind is ParameterKind.CHOICE or self.maximum is not None:
            return self.allowed(0)
        return f"da {_text(self.minimum)} alla leva massima del flusso"

    def maximum_with(self, max_leverage: int) -> Decimal:
        return Decimal(max_leverage) if self.maximum is None else self.maximum

    def parsed(self, text: str | None) -> StrategyValue:
        """The value written as text, as the API and the saved versions carry it; empty is nothing, and a text that is
        not a number stays a text, which a number parameter refuses.
        """
        if text is None or not text.strip():
            return None
        written = text.strip()
        if self.kind is ParameterKind.CHOICE:
            return written
        try:
            return Decimal(written.replace(",", "."))
        except InvalidOperation:
            return written

    def refusal(self, value: StrategyValue, max_leverage: int) -> StrategyParameterOutOfRangeError | None:
        """The refusal of a value the parameter does not admit, None for one it admits."""
        if value is None and self.optional:
            return None
        if self._admits(value, max_leverage):
            return None
        return StrategyParameterOutOfRangeError(self.key, self.allowed(max_leverage))

    def _admits(self, value: StrategyValue, max_leverage: int) -> bool:
        if self.kind is ParameterKind.CHOICE:
            return isinstance(value, str) and value in self.choices
        if not isinstance(value, Decimal) or not value.is_finite():
            return False
        if self.kind is ParameterKind.WHOLE and value != value.to_integral_value():
            return False
        return (self.minimum is None or self.minimum <= value) and value <= self.maximum_with(max_leverage)


# A parameter of a classic strategy as a request writes it: a number, a word, or None for an optional one left empty.
type WrittenParameter = Decimal | str | None


def written_parameters(parameters: Mapping[str, WrittenParameter]) -> dict[str, str | None]:
    """The parameters a request writes, as text, as the rules of the strategy read them (ADR 0018)."""
    return {key: None if value is None else str(value) for key, value in parameters.items()}


def value_text(value: StrategyValue) -> str | None:
    """A value as the API and the saved versions write it: the number without trailing zeros, the word as it is."""
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    return value


def values_text(values: Mapping[str, StrategyValue]) -> dict[str, str | None]:
    """The values of a strategy as the API and the saved versions write them, each by its parameter."""
    return {key: value_text(value) for key, value in values.items()}


def readable_value(value: StrategyValue) -> str:
    """A value as the user reads it in Italian: decimal comma, «vuoto» for nothing."""
    if value is None:
        return "vuoto"
    if isinstance(value, Decimal):
        return number_text(value)
    return value


def _text(value: Decimal | None) -> str:
    return "" if value is None else number_text(value)

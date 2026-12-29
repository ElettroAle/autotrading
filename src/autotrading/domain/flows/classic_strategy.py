from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal

from autotrading.domain.flows.errors import StrategyParameterError, UnknownStrategyPresetError
from autotrading.domain.flows.source_data import SourceData
from autotrading.domain.flows.strategy_decision import StrategyDecision
from autotrading.domain.flows.strategy_parameter import StrategyParameter, StrategyValue
from autotrading.domain.flows.trade_side import TradeSide

type StrategyValues = Mapping[str, StrategyValue]


@dataclass(frozen=True, slots=True)
class StrategyPreset:
    """A ready configuration of a strategy: a name and the values of its parameters (R7.1.1, R7.2.6)."""

    name: str
    values: StrategyValues


# The longest change in hours the hourly candles of the indicators give: beyond it the change is read on whole days.
LONGEST_HOURLY_CHANGE = 720
HOURS_IN_A_DAY = 24
CHANGE_VALUES = "tendenza."


@dataclass(frozen=True, slots=True)
class PriceChange:
    """The change of the price a strategy reads for every asset: over hours, or over the whole days of the period
    beyond the longest change in hours, as the indicators give them (R7.2.5).
    """

    hours: int

    @property
    def in_days(self) -> bool:
        return self.hours > LONGEST_HOURLY_CHANGE

    @property
    def days(self) -> int:
        return self.hours // HOURS_IN_A_DAY

    @property
    def value_name(self) -> str:
        """The name of the value among those the source reads for the asset."""
        if self.in_days:
            return f"{CHANGE_VALUES}variazione_{self.days}g"
        return f"{CHANGE_VALUES}variazione_{self.hours}h"


@dataclass(frozen=True, slots=True)
class DailyVolatility:
    """The volatility of the last days a strategy reads for every asset, as the indicators give it (R7.2.7)."""

    days: int

    @property
    def value_name(self) -> str:
        """The name of the value among those the source reads for the asset."""
        return f"{CHANGE_VALUES}volatilita_{self.days}g"


type StrategyReading = PriceChange | DailyVolatility


@dataclass(frozen=True, slots=True)
class StrategySource:
    """A source the strategy activates, with what it needs to read: the flow has it read-only, with the parameters the
    selection of the sources derives from it (R7.1.1).
    """

    name: str
    reading: StrategyReading


@dataclass(frozen=True, slots=True)
class OpeningPlan:
    """How many positions the strategy may hold together, with the margin of each in percent of the money of the flow
    and their leverage: what the risk limits of the flow are compared with (R7.1.1).
    """

    positions: int
    margin_percent: Decimal
    leverage: Decimal

    @property
    def value_percent(self) -> Decimal:
        return self.margin_percent * self.leverage


@dataclass(frozen=True, slots=True)
class StrategyCycle:
    """What a classic strategy decides on in a cycle: the assets of the flow, the data its sources read and the side of
    every position open on them.
    """

    assets: tuple[str, ...]
    data: Sequence[SourceData]
    positions: Mapping[str, TradeSide]


class ClassicStrategy(ABC):
    """A strategy of the catalog: name, what it does, labels, parameters in groups, presets, the sources it activates
    and the decision it takes at every cycle, without a model (R7.1.1, ADR tipo-di-strategia-e-forza-relativa-
    deterministica).
    """

    key: str
    name: str
    description: str
    labels: tuple[str, ...]
    parameters: tuple[StrategyParameter, ...]
    presets: tuple[StrategyPreset, ...]

    @property
    def defaults(self) -> dict[str, StrategyValue]:
        return {parameter.key: parameter.default for parameter in self.parameters}

    def parameter(self, key: str) -> StrategyParameter | None:
        return next((parameter for parameter in self.parameters if parameter.key == key), None)

    def preset(self, name: str) -> StrategyPreset:
        preset = next((preset for preset in self.presets if preset.name == name), None)
        if preset is None:
            raise UnknownStrategyPresetError(name)
        return preset

    def refusals(self, values: StrategyValues, assets: int, max_leverage: int) -> tuple[StrategyParameterError, ...]:
        """Every value outside what its parameter admits; with all of them admitted, the rules among them."""
        refused = tuple(
            refusal
            for parameter in self.parameters
            if (refusal := parameter.refusal(values.get(parameter.key), max_leverage)) is not None
        )
        if refused:
            return refused
        among = self.refusal_among(values, assets)
        return () if among is None else (among,)

    @abstractmethod
    def refusal_among(self, values: StrategyValues, assets: int) -> StrategyParameterError | None:
        """The rules among the parameters and the assets of the flow, beyond the values each parameter admits; a flow
        without assets yet, a draft, has none to count.
        """

    @abstractmethod
    def sources(self, values: StrategyValues) -> tuple[StrategySource, ...]: ...

    @abstractmethod
    def summary(self, values: StrategyValues, assets: int, cycle_minutes: int) -> str:
        """The strategy in one Italian sentence, with the values of the flow."""

    @abstractmethod
    def opening_plan(self, values: StrategyValues) -> OpeningPlan: ...

    @abstractmethod
    def stop_loss_percent(self, values: StrategyValues) -> Decimal:
        """The stop loss of every opening, as a distance in percent from the entry price."""

    @abstractmethod
    def take_profit_percent(self, values: StrategyValues) -> Decimal | None:
        """The take profit of every opening, as a distance in percent from the entry price; None for none."""

    @abstractmethod
    def decide(self, values: StrategyValues, cycle: StrategyCycle) -> StrategyDecision: ...

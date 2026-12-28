from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal

from autotrading.domain.flows.classic_strategy import (
    ClassicStrategy,
    OpeningPlan,
    StrategyCycle,
    StrategySource,
    StrategyValues,
)
from autotrading.domain.flows.errors import StrategyParameterError, UnknownStrategyParameterError
from autotrading.domain.flows.risk_limits import RiskLimits
from autotrading.domain.flows.strategy_catalog import classic_strategy_of
from autotrading.domain.flows.strategy_decision import StrategyDecision
from autotrading.domain.flows.strategy_parameter import StrategyParameter, StrategyValue, readable_value
from autotrading.domain.italian_text import number_text


@dataclass(frozen=True, slots=True)
class ParameterDifference:
    """A parameter of the strategy that changed between two versions, as text: «forti 5 → 4» (R7.1.1)."""

    parameter: str
    before: str
    after: str


@dataclass(frozen=True, slots=True)
class ClassicStrategySetup:
    """The classic strategy of a flow: the strategy of the catalog, the value of every one of its parameters and the
    preset it started from, if any (R7.1.1, ADR tipo-di-strategia-e-forza-relativa-deterministica).

    The values are whole: those not given are the ones of the preset, or the defaults of the strategy.
    """

    strategy_key: str
    values: StrategyValues = field(default_factory=lambda: frozendict({}))
    preset: str | None = None

    @classmethod
    def of(cls, strategy_key: str, given: Mapping[str, str | None], preset: str | None) -> ClassicStrategySetup:
        """The setup from the values written as text, as the API and the saved versions carry them."""
        strategy = classic_strategy_of(strategy_key)
        start = strategy.defaults if preset is None else dict(strategy.preset(preset).values)
        written = {key: _parameter_of(strategy, key).parsed(text) for key, text in given.items()}
        return cls(strategy_key, frozendict({**start, **written}), preset)

    @property
    def strategy(self) -> ClassicStrategy:
        return classic_strategy_of(self.strategy_key)

    @property
    def name(self) -> str:
        return self.strategy.name

    def check(self, assets: int, max_leverage: int) -> None:
        """Every value within what its parameter admits, then the rules of the strategy among them: the first refusal
        is raised.
        """
        refusals = self.refusals(assets, max_leverage)
        if refusals:
            raise refusals[0]

    def refusals(self, assets: int, max_leverage: int) -> tuple[StrategyParameterError, ...]:
        return self.strategy.refusals(self.values, assets, max_leverage)

    @property
    def modified(self) -> bool:
        """The values differ from those of the preset the flow started from."""
        if self.preset is None:
            return False
        return dict(self.values) != dict(self.strategy.preset(self.preset).values)

    @property
    def sources(self) -> tuple[StrategySource, ...]:
        return self.strategy.sources(self.values)

    @property
    def stop_loss_percent(self) -> Decimal:
        return self.strategy.stop_loss_percent(self.values)

    @property
    def take_profit_percent(self) -> Decimal | None:
        return self.strategy.take_profit_percent(self.values)

    def summary(self, assets: int, cycle_minutes: int) -> str:
        return self.strategy.summary(self.values, assets, cycle_minutes)

    def warnings(self, caps: ExposureCaps) -> tuple[str, ...]:
        """Where the risk limits of the flow would cut the orders the strategy may give, with the computation (R7.1.1).

        The warnings never refuse: the flow saves, and the risk check reduces the openings beyond the limits.
        """
        return risk_warnings(self.strategy.opening_plan(self.values), caps)

    def decide(self, cycle: StrategyCycle) -> StrategyDecision:
        return self.strategy.decide(self.values, cycle)

    def differences(self, before: ClassicStrategySetup) -> tuple[ParameterDifference, ...]:
        """The parameters whose value changed since the version before, in the order of the strategy."""
        if before.strategy_key != self.strategy_key:
            return ()
        return tuple(
            ParameterDifference(parameter.label.lower(), readable_value(old), readable_value(new))
            for parameter in self.strategy.parameters
            if (old := before.values.get(parameter.key)) != (new := self.values.get(parameter.key))
        )

    def value_of(self, key: str) -> StrategyValue:
        return self.values.get(key)


@dataclass(frozen=True, slots=True)
class ExposureCaps:
    """The exposure limits of a flow, per operation and on the whole, each optional: what the warnings compare the
    plan of the strategy with, also while the form is being filled (R7.1.1).
    """

    margin_percent: Decimal | None = None
    value_percent: Decimal | None = None
    total_margin_percent: Decimal | None = None
    total_value_percent: Decimal | None = None

    @classmethod
    def of(cls, limits: RiskLimits) -> ExposureCaps:
        return cls(
            limits.max_margin_exposure_percent,
            limits.max_value_exposure_percent,
            limits.max_total_margin_exposure_percent,
            limits.max_total_value_exposure_percent,
        )


def risk_warnings(plan: OpeningPlan, caps: ExposureCaps) -> tuple[str, ...]:
    """The limits of the flow below what the plan of the strategy opens: per operation, then on the whole."""
    warnings: list[str] = []
    margin, value = plan.margin_percent, plan.value_percent
    per_margin, per_value = caps.margin_percent, caps.value_percent
    if per_margin is not None and margin > per_margin:
        warnings.append(
            f"una posizione da {_percent(margin)} di margine supera il massimo per operazione del "
            f"{_percent(per_margin)}: ogni apertura verrebbe ridotta"
        )
    if per_value is not None and value > per_value:
        warnings.append(
            f"una posizione da {_percent(margin)} di margine con leva {number_text(plan.leverage)} vale "
            f"{_percent(value)}, il massimo per operazione è {_percent(per_value)}: ogni apertura verrebbe ridotta"
        )
    total_margin, total_value = caps.total_margin_percent, caps.total_value_percent
    if total_margin is not None and plan.positions * margin > total_margin:
        warnings.append(
            f"{plan.positions} posizioni da {_percent(margin)} di margine fanno {_percent(plan.positions * margin)}, "
            f"il massimo complessivo è {_percent(total_margin)}: le ultime aperture verrebbero ridotte"
        )
    if total_value is not None and plan.positions * value > total_value:
        warnings.append(
            f"{plan.positions} posizioni da {_percent(value)} di valore fanno {_percent(plan.positions * value)}, "
            f"il massimo complessivo è {_percent(total_value)}: le ultime aperture verrebbero ridotte"
        )
    return tuple(warnings)


def _parameter_of(strategy: ClassicStrategy, key: str) -> StrategyParameter:
    parameter = strategy.parameter(key)
    if parameter is None:
        raise UnknownStrategyParameterError(key)
    return parameter


def _percent(value: Decimal) -> str:
    return f"{number_text(value)}%"

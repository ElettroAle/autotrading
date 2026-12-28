from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal

from autotrading.domain.flows.classic_strategy_setup import ClassicStrategySetup
from autotrading.domain.flows.cycle_start_time import CycleStartTime
from autotrading.domain.flows.flow_configuration import FlowConfiguration
from autotrading.domain.flows.risk_limits import (
    LEVERAGE,
    MARGIN_EXPOSURE,
    TOTAL_MARGIN_EXPOSURE,
    TOTAL_VALUE_EXPOSURE,
    VALUE_EXPOSURE,
)
from autotrading.domain.flows.selections import ActiveSource, AdapterParameterValue, ModelSelection, SourceSelection
from autotrading.domain.italian_text import money_text, number_text

NONE = "nessuno"
DEFAULT = "predefinito"
DEFAULT_STOP_LOSS = "stop loss predefinito"
DEFAULT_TAKE_PROFIT = "take profit predefinito"
MINIMUM_CONFIDENCE = "confidenza minima"
NO_MINIMUM_CONFIDENCE = "nessuna"
MEMORY = "memoria"
TRAILING_DISTANCE = "distanza dello stop che segue"
TRAILING_ACTIVATION = "attivazione dello stop che segue"
TRAILING_BREAKEVEN = "pareggio"
TRAILING_MAX_PROFIT = "massimo profitto raggiunto nel contesto dell'agente"
CONSECUTIVE_LOSS_LIMIT = "blocco delle riaperture dopo perdite consecutive"
ACCOUNT_EXPOSURE_FOR_AGENT = "esposizione del conto nel contesto dell'agente"
FEES_FOR_AGENT = "commissioni nel contesto dell'agente"
EXECUTION = "esecuzione"
LIMIT_WAIT = "tempo di attesa"
PARTIAL_CLOSE = "chiusura parziale"
CYCLE_START_TIME = "orario di partenza"
ASSET_UNIVERSE = "universo automatico"
STRATEGY_KIND = "tipo di strategia"
CLASSIC_STRATEGY = "strategia"
STARTING_PRESET = "configurazione di partenza"


@dataclass(frozen=True, slots=True)
class ConfigurationDifference:
    """One part of the configuration that changed between two versions, as text (R1.1.3)."""

    part: str
    before: str
    after: str


def differences(before: FlowConfiguration, after: FlowConfiguration) -> tuple[ConfigurationDifference, ...]:
    """The parts that differ, in the order of the configuration, then the parameters of the classic strategy that
    changed (R7.1.1); the version number itself is not a part.
    """
    texts = ((part, text_of(before), text_of(after)) for part, text_of in _PARTS)
    parts = tuple(ConfigurationDifference(part, old, new) for part, old, new in texts if old != new)
    return (*parts, *_parameter_differences(before, after))


def _parameter_differences(before: FlowConfiguration, after: FlowConfiguration) -> tuple[ConfigurationDifference, ...]:
    old, new = before.assigned_classic_strategy, after.assigned_classic_strategy
    if old is None or new is None:
        return ()
    return tuple(
        ConfigurationDifference(change.parameter, change.before, change.after) for change in new.differences(old)
    )


def _model(model: ModelSelection | None) -> str:
    return NONE if model is None else model.name


def _model_parameters(model: ModelSelection | None) -> str:
    return NONE if model is None else _parameters(model.parameters)


def _strategy(strategy: ClassicStrategySetup | None) -> str:
    return NONE if strategy is None else strategy.name


def _preset(strategy: ClassicStrategySetup | None) -> str:
    return NONE if strategy is None or strategy.preset is None else strategy.preset


def _parameters(parameters: Mapping[str, object]) -> str:
    return ", ".join(f"{key} {parameters[key]}" for key in sorted(parameters)) or NONE


def _source(source: SourceSelection) -> str:
    """Every adapter of the source with its weight and its parameters (R4.1.1)."""
    return "; ".join(
        f"{ActiveSource(source.name, adapter.name).label} (peso {adapter.weight}"
        + "".join(f", {key} {_parameter(adapter.parameters[key])}" for key in sorted(adapter.parameters))
        + ")"
        for adapter in source.adapters
    )


def _parameter(value: AdapterParameterValue) -> str:
    """A list as the user writes it: [7, 30, 90]."""
    if isinstance(value, tuple):
        return f"[{', '.join(str(each) for each in value)}]"
    return str(value)


def _money(amount: Decimal | None) -> str:
    return NONE if amount is None else money_text(amount)


def _count(count: int | None) -> str:
    return NONE if count is None else str(count)


def _minutes(minutes: int | None) -> str:
    return NONE if minutes is None else f"{minutes} minuti"


def _start_time(start_time: CycleStartTime | None) -> str:
    return NONE if start_time is None else f"{start_time} UTC"


def _percent(percent: Decimal | None) -> str:
    return NONE if percent is None else f"{number_text(percent)}%"


_PARTS: tuple[tuple[str, Callable[[FlowConfiguration], str]], ...] = (
    ("asset", lambda configuration: ", ".join(configuration.assets)),
    (ASSET_UNIVERSE, lambda configuration: str(configuration.asset_universe or NONE)),
    ("intervallo di ciclo", lambda configuration: f"{configuration.cycle_interval.minutes} minuti"),
    (CYCLE_START_TIME, lambda configuration: _start_time(configuration.cycle_start_time)),
    (STRATEGY_KIND, lambda configuration: configuration.strategy_kind.label),
    (CLASSIC_STRATEGY, lambda configuration: _strategy(configuration.assigned_classic_strategy)),
    (STARTING_PRESET, lambda configuration: _preset(configuration.assigned_classic_strategy)),
    ("modello", lambda configuration: _model(configuration.model)),
    ("parametri del modello", lambda configuration: _model_parameters(configuration.model)),
    ("fonti", lambda configuration: "; ".join(_source(source) for source in configuration.sources) or NONE),
    ("istruzioni", lambda configuration: configuration.instructions),
    (LEVERAGE, lambda configuration: str(configuration.risk_limits.max_leverage)),
    (MARGIN_EXPOSURE, lambda configuration: _percent(configuration.risk_limits.max_margin_exposure_percent)),
    (VALUE_EXPOSURE, lambda configuration: _percent(configuration.risk_limits.max_value_exposure_percent)),
    (
        TOTAL_MARGIN_EXPOSURE,
        lambda configuration: _percent(configuration.risk_limits.max_total_margin_exposure_percent),
    ),
    (
        TOTAL_VALUE_EXPOSURE,
        lambda configuration: _percent(configuration.risk_limits.max_total_value_exposure_percent),
    ),
    ("capitale allocato", lambda configuration: _money(configuration.allocated_capital)),
    ("porta al minimo", lambda configuration: "sì" if configuration.bring_to_minimum else "no"),
    (
        "system prompt",
        lambda configuration: DEFAULT if configuration.system_prompt is None else configuration.system_prompt,
    ),
    (
        "cicli falliti consecutivi massimi",
        lambda configuration: _count(configuration.max_consecutive_failures),
    ),
    ("perdita giornaliera massima", lambda configuration: _percent(configuration.max_daily_loss_percent)),
    ("perdita massima dal picco", lambda configuration: _percent(configuration.max_drawdown_percent)),
    ("ripresa delle aperture", lambda configuration: configuration.openings_resume.label),
    (DEFAULT_STOP_LOSS, lambda configuration: _percent(configuration.protection_defaults.stop_loss_percent)),
    (DEFAULT_TAKE_PROFIT, lambda configuration: _percent(configuration.protection_defaults.take_profit_percent)),
    (
        MINIMUM_CONFIDENCE,
        lambda configuration: str(configuration.minimum_confidence or NO_MINIMUM_CONFIDENCE),
    ),
    (MEMORY, lambda configuration: str(configuration.memory)),
    (TRAILING_DISTANCE, lambda configuration: _percent(configuration.trailing_stop.distance_percent)),
    (TRAILING_ACTIVATION, lambda configuration: _percent(configuration.trailing_stop.activation_percent)),
    (TRAILING_BREAKEVEN, lambda configuration: _percent(configuration.trailing_stop.breakeven_percent)),
    (TRAILING_MAX_PROFIT, lambda configuration: "sì" if configuration.trailing_stop.max_profit_in_context else "no"),
    (CONSECUTIVE_LOSS_LIMIT, lambda configuration: str(configuration.consecutive_loss_limit or NONE)),
    (ACCOUNT_EXPOSURE_FOR_AGENT, lambda configuration: "sì" if configuration.account_exposure_for_agent else "no"),
    (FEES_FOR_AGENT, lambda configuration: "sì" if configuration.fees_for_agent else "no"),
    (PARTIAL_CLOSE, lambda configuration: "sì" if configuration.partial_close else "no"),
    (EXECUTION, lambda configuration: configuration.execution.label),
    (LIMIT_WAIT, lambda configuration: _minutes(configuration.limit_wait_minutes)),
)

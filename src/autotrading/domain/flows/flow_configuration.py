from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from decimal import Decimal

from autotrading.domain.flows.asset_universe import AssetUniverse
from autotrading.domain.flows.classic_strategy_setup import ClassicStrategySetup
from autotrading.domain.flows.consecutive_loss_limit import ConsecutiveLossLimit
from autotrading.domain.flows.cycle_interval import CycleInterval
from autotrading.domain.flows.cycle_start_time import CycleStartTime
from autotrading.domain.flows.errors import (
    AllocatedCapitalNotPositiveError,
    AssetsRequiredError,
    ClassicStrategyRequiredError,
    FlowAssignmentMissingError,
    MaxConsecutiveFailuresOutOfRangeError,
    MaxLossOutOfRangeError,
    ModelRequiredError,
    RepeatedSourceError,
    RuleBasedStrategyUnavailableError,
    SourceNotSelectedError,
)
from autotrading.domain.flows.execution_mode import ExecutionMode
from autotrading.domain.flows.flow_memory import FlowMemory
from autotrading.domain.flows.flow_setting import FlowSetting
from autotrading.domain.flows.memory_entry import AssetMemory
from autotrading.domain.flows.minimum_confidence import MinimumConfidence
from autotrading.domain.flows.openings_resume import OpeningsResume
from autotrading.domain.flows.protection_defaults import ProtectionDefaults
from autotrading.domain.flows.risk_check import RiskPolicy
from autotrading.domain.flows.risk_limits import RiskLimits
from autotrading.domain.flows.selections import ActiveSource, ModelSelection, SourceSelection
from autotrading.domain.flows.strategy_kind import StrategyKind
from autotrading.domain.flows.system_prompt import (
    PromptSubject,
    checked_system_prompt,
    default_system_prompt,
    rendered_system_prompt,
)
from autotrading.domain.flows.trailing_stop import TrailingStop

FEWEST_CONSECUTIVE_FAILURES = 1
MOST_CONSECUTIVE_FAILURES = 100
LOWEST_MAX_LOSS = Decimal("0.1")
HIGHEST_MAX_LOSS = Decimal(100)


def assets_of(names: Iterable[str]) -> tuple[str, ...]:
    """The assets in upper case, each once, in the order given."""
    assets = tuple(dict.fromkeys(name.strip().upper() for name in names if name.strip()))
    if not assets:
        raise AssetsRequiredError
    return assets


@dataclass(frozen=True, slots=True)
class FlowConfiguration:
    """One immutable, numbered version of what a flow does (R1.1.1, R1.1.3).

    Assets and allocated capital are missing only in the versions of a draft: the flow requires them out of draft
    (ADR 0124). The model belongs to a discretionary flow alone: a classic flow decides with its strategy (R7.1.1).
    """

    version: int
    assets: tuple[str, ...]
    cycle_interval: CycleInterval
    model: ModelSelection | None
    sources: tuple[SourceSelection, ...]
    instructions: str
    risk_limits: RiskLimits
    allocated_capital: Decimal | None
    # Off unless the user chooses it: an opening below the exchange minimum is blocked (R1.5.4).
    bring_to_minimum: bool = False
    # The default of the platform unless the user writes their own, so a flow follows the updates of the default
    # until then (R1.4.8).
    system_prompt: str | None = None
    # No maximum unless the user sets one: the flow keeps trying at every cycle (R3.2.4).
    max_consecutive_failures: int | None = None
    # No maximum loss unless the user sets one; suspended openings resume by hand unless the user chooses the next day
    # (R3.2.2).
    max_daily_loss_percent: Decimal | None = None
    max_drawdown_percent: Decimal | None = None
    openings_resume: OpeningsResume = OpeningsResume.MANUAL
    # A stop loss of 5% and no take profit unless the user chooses others; the existing flows got the same (R3.1.2).
    protection_defaults: ProtectionDefaults = field(default_factory=ProtectionDefaults)
    # None unless the user sets one: every opening goes on whatever the confidence of the agent (R3.1.4).
    minimum_confidence: MinimumConfidence | None = None
    # Off unless the user turns it on: the agent decides on the data of the cycle alone (R5.3.4).
    memory: FlowMemory = field(default_factory=FlowMemory)
    # Empty and off unless the user sets it: the stop moves only when the agent updates it (R5.5.1).
    trailing_stop: TrailingStop = field(default_factory=TrailingStop)
    # None unless the user sets it: consecutive losses on a side never block the openings on it (R5.5.2).
    consecutive_loss_limit: ConsecutiveLossLimit | None = None
    # Off unless the user turns it on: the agent sees the flow alone, never the other flows of its account (R5.5.5).
    account_exposure_for_agent: bool = False
    # Off unless the user turns it on: the agent does not see the cost of opening and closing a position (R5.5.6).
    fees_for_agent: bool = False
    # At market unless the user chooses the limit; the wait exists only at limit, in whole minutes (R1.5.6).
    execution: ExecutionMode = ExecutionMode.MARKET
    limit_wait_minutes: int | None = None
    # Off unless the user turns it on: the agent closes a position only whole (R5.4.1, ADR
    # chiusura-parziale-in-percentuale).
    partial_close: bool = False
    # None unless the user sets one: the cycles start from the start or the resume of the flow (R1.1.9).
    cycle_start_time: CycleStartTime | None = None
    # None unless the user chooses it: the assets are the list the user gives. With it, the assets in force are those of
    # the latest update of the universe, the list given before until the first one (R7.2.4, ADR
    # universo-automatico-degli-asset-per-volume).
    asset_universe: AssetUniverse | None = None
    # Discretionary unless the user chooses another kind: the flows saved before the kinds decide with the agent
    # (R7.1.1, ADR tipo-di-strategia-e-forza-relativa-deterministica).
    strategy_kind: StrategyKind = StrategyKind.DISCRETIONARY
    classic_strategy: ClassicStrategySetup | None = None

    def __post_init__(self) -> None:
        self._check_strategy()
        names = [source.name for source in self.sources]
        repeated = next((name for name in names if names.count(name) > 1), None)
        if repeated is not None:
            raise RepeatedSourceError(repeated)
        capital = self.allocated_capital
        if capital is not None and (not capital.is_finite() or capital <= 0):
            raise AllocatedCapitalNotPositiveError
        if self.system_prompt is not None:
            checked_system_prompt(self.system_prompt)
        maximum = self.max_consecutive_failures
        if maximum is not None and not FEWEST_CONSECUTIVE_FAILURES <= maximum <= MOST_CONSECUTIVE_FAILURES:
            raise MaxConsecutiveFailuresOutOfRangeError
        _check_max_loss(self.max_daily_loss_percent, FlowSetting.MAX_DAILY_LOSS)
        _check_max_loss(self.max_drawdown_percent, FlowSetting.MAX_DRAWDOWN)
        self.execution.check_wait(self.limit_wait_minutes, self.cycle_interval)
        if self.cycle_start_time is not None:
            self.cycle_start_time.check_interval(self.cycle_interval.duration)

    def _check_strategy(self) -> None:
        if self.strategy_kind is StrategyKind.RULE_BASED:
            raise RuleBasedStrategyUnavailableError
        if self.strategy_kind is StrategyKind.DISCRETIONARY:
            if self.model is None:
                raise ModelRequiredError
            return
        if self.classic_strategy is None:
            raise ClassicStrategyRequiredError
        self.classic_strategy.check(len(self.assets), self.risk_limits.max_leverage)

    @property
    def assigned_classic_strategy(self) -> ClassicStrategySetup | None:
        """The classic strategy the flow decides with; None for a flow that decides with the agent (R7.1.1)."""
        if self.strategy_kind is not StrategyKind.CLASSIC:
            return None
        return self.classic_strategy

    @property
    def decider_strategy_key(self) -> str | None:
        """The key of the classic strategy the flow decides with; None for a flow that decides with the agent."""
        strategy = self.assigned_classic_strategy
        return None if strategy is None else strategy.strategy_key

    @property
    def assigned_model(self) -> ModelSelection:
        """The model of a flow that decides with the agent: every discretionary flow has one (R7.1.1)."""
        if self.model is None:
            raise ModelRequiredError
        return self.model

    @property
    def decider(self) -> str:
        """What decides, as the lists of the flows show it where the model stood: the model of a discretionary flow,
        the strategy of a classic one (R7.1.1).
        """
        strategy = self.assigned_classic_strategy
        if strategy is not None:
            return strategy.name
        return self.assigned_model.name

    @property
    def stop_loss_percent(self) -> Decimal:
        """The stop loss of the openings where no level is given: the one of the classic strategy, otherwise the default
        of the flow (R3.1.2, R7.2.5).
        """
        strategy = self.assigned_classic_strategy
        return self.protection_defaults.stop_loss_percent if strategy is None else strategy.stop_loss_percent

    @property
    def take_profit_percent(self) -> Decimal | None:
        strategy = self.assigned_classic_strategy
        return self.protection_defaults.take_profit_percent if strategy is None else strategy.take_profit_percent

    @property
    def assets_required(self) -> bool:
        """Only the list needs its assets from the user: the universe chooses its own at the first cycle (R7.2.4)."""
        return self.asset_universe is None

    @property
    def assigned_capital(self) -> Decimal:
        """The allocated capital of a configuration that has one: every flow out of draft (ADR 0124)."""
        if self.allocated_capital is None:
            raise FlowAssignmentMissingError(("capitale allocato",))
        return self.allocated_capital

    def covers(self, asset: str) -> bool:
        """The flow trades only its own assets: a position on another asset belongs to someone else."""
        return asset in self.assets

    def held[T](self, positions: Iterable[T], asset_of: Callable[[T], str]) -> tuple[T, ...]:
        """The positions of the account that belong to the flow: those on its assets."""
        return tuple(position for position in positions if self.covers(asset_of(position)))

    def source(self, name: str) -> SourceSelection:
        """The active source of the flow with that name, as the configuration of the cycle selects it (R1.3.2)."""
        selection = next((selected for selected in self.sources if selected.name == name), None)
        if selection is None:
            raise SourceNotSelectedError(name)
        return selection

    @property
    def active_sources(self) -> tuple[ActiveSource, ...]:
        """Every adapter of every active source, in the order of the configuration: the cycle reads each one
        (R4.1.1).
        """
        return tuple(active for source in self.sources for active in source.active)

    @property
    def system_prompt_template(self) -> str:
        """The template in force: the user's own, or the default of the platform for the option of the partial close
        (R1.4.8, R5.4.1).
        """
        if self.system_prompt is None:
            return default_system_prompt(partial_close=self.partial_close)
        return self.system_prompt

    def rendered_system_prompt(self, actions: tuple[str, ...], memory: tuple[AssetMemory, ...] | None = None) -> str:
        """The system prompt the agent receives, with the values of this configuration and the memory of the flow,
        None with the memory off (R1.4.8, R5.3.4).
        """
        return rendered_system_prompt(self.system_prompt_template, PromptSubject(self, actions, memory))

    @property
    def risk_policy(self) -> RiskPolicy:
        """The minimum confidence concerns the agent alone: a classic strategy gives none (R7.1.1)."""
        minimum = None if self.assigned_classic_strategy is not None else self.minimum_confidence
        return RiskPolicy(self.risk_limits, self.bring_to_minimum, minimum)


def _check_max_loss(percent: Decimal | None, setting: FlowSetting) -> None:
    if percent is not None and not (percent.is_finite() and LOWEST_MAX_LOSS <= percent <= HIGHEST_MAX_LOSS):
        raise MaxLossOutOfRangeError(setting)

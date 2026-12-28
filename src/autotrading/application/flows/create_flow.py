import logging
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import TypedDict
from uuid import UUID

from autotrading.application.flows.errors import FlowNameInUseError
from autotrading.application.flows.flow_account import read_free_capital
from autotrading.application.flows.ports import (
    AdapterRequest,
    FlowAccountPorts,
    FlowRepositoryPort,
    MarketsPort,
    ModelSettingsPort,
    SourceSettingsPort,
    StrategySourcesPort,
)
from autotrading.application.flows.tradable_assets import require_tradable
from autotrading.domain.flows.asset_conflict import require_assets_free
from autotrading.domain.flows.asset_universe import AssetUniverse
from autotrading.domain.flows.classic_strategy_setup import ClassicStrategySetup
from autotrading.domain.flows.consecutive_loss_limit import ConsecutiveLossLimit
from autotrading.domain.flows.cycle_interval import CycleInterval
from autotrading.domain.flows.cycle_start_time import CycleStartTime
from autotrading.domain.flows.errors import ClassicStrategyRequiredError, ModelRequiredError
from autotrading.domain.flows.execution_mode import ExecutionMode
from autotrading.domain.flows.flow import FIRST_VERSION, Flow
from autotrading.domain.flows.flow_configuration import FlowConfiguration, assets_of
from autotrading.domain.flows.flow_memory import FlowMemory
from autotrading.domain.flows.flow_name import FlowName
from autotrading.domain.flows.minimum_confidence import MinimumConfidence
from autotrading.domain.flows.openings_resume import OpeningsResume
from autotrading.domain.flows.protection_defaults import ProtectionDefaults
from autotrading.domain.flows.risk_limits import RiskLimits
from autotrading.domain.flows.selections import ModelSelection, SourceSelection
from autotrading.domain.flows.strategy_kind import StrategyKind
from autotrading.domain.flows.trailing_stop import TrailingStop
from autotrading.domain.tenancy.tenant_id import TenantId

operations = logging.getLogger("autotrading.flows")


@dataclass(frozen=True, slots=True)
class SourceRequest:
    """An active source with the adapters the user chose (R4.1.1)."""

    name: str
    adapters: tuple[AdapterRequest, ...] = ()


@dataclass(frozen=True, slots=True)
class MemoryRequest:
    """The parts of the memory of the flow the user gives; a part not given keeps the value it has, the default for a
    new flow (R5.3.4, R5.3.5, R5.3.7).

    A length not given cannot say «no limit»: `unlimited_text_length` takes the limit away, as the parts of a
    configuration that may be removed, and prevails over a length given with it.
    """

    active: bool | None = None
    decisions: int | None = None
    days: int | None = None
    text_length: int | None = None
    all_decisions: bool | None = None
    summary: bool | None = None
    other_assets: bool | None = None
    unlimited_text_length: bool = False

    @classmethod
    def of(cls, memory: FlowMemory) -> MemoryRequest:
        """Every part of the memory given, so a strategy file brings it back as it was (R2.5.2)."""
        return cls(
            active=memory.active,
            decisions=memory.decisions,
            days=memory.days,
            text_length=memory.text_length,
            all_decisions=memory.all_decisions,
            summary=memory.summary,
            other_assets=memory.other_assets,
            unlimited_text_length=memory.text_length is None,
        )

    def applied_to(self, memory: FlowMemory) -> FlowMemory:
        return memory.changed(
            active=_given(self.active, memory.active),
            decisions=_given(self.decisions, memory.decisions),
            days=_given(self.days, memory.days),
            text_length=None if self.unlimited_text_length else _given(self.text_length, memory.text_length),
            all_decisions=_given(self.all_decisions, memory.all_decisions),
            summary=_given(self.summary, memory.summary),
            other_assets=_given(self.other_assets, memory.other_assets),
        )


@dataclass(frozen=True, slots=True)
class TrailingStopRequest:
    """The parts of the stop that follows the price the user gives; a part not given keeps the value it has, empty for a
    new flow (R5.5.1, ADR impostazioni-dello-stop-che-segue-il-prezzo).

    A part not given cannot say «none»: the `remove_*` flags take a part away, as the parts of a configuration that may
    be removed, and prevail over a value given with them.
    """

    distance_percent: Decimal | None = None
    activation_percent: Decimal | None = None
    breakeven_percent: Decimal | None = None
    max_profit_in_context: bool | None = None
    remove_distance: bool = False
    remove_activation: bool = False
    remove_breakeven: bool = False

    @classmethod
    def of(cls, trailing: TrailingStop) -> TrailingStopRequest:
        """Every part given, so a strategy file brings it back as it was (R2.5.2)."""
        return cls(
            distance_percent=trailing.distance_percent,
            activation_percent=trailing.activation_percent,
            breakeven_percent=trailing.breakeven_percent,
            max_profit_in_context=trailing.max_profit_in_context,
        )

    def applied_to(self, trailing: TrailingStop) -> TrailingStop:
        return trailing.changed(
            distance_percent=_removable(self.distance_percent, trailing.distance_percent, removed=self.remove_distance),
            activation_percent=_removable(
                self.activation_percent, trailing.activation_percent, removed=self.remove_activation
            ),
            breakeven_percent=_removable(
                self.breakeven_percent, trailing.breakeven_percent, removed=self.remove_breakeven
            ),
            max_profit_in_context=_given(self.max_profit_in_context, trailing.max_profit_in_context),
        )


@dataclass(frozen=True, slots=True)
class ConsecutiveLossLimitRequest:
    """The limit of consecutive losses the user gives, whole (R5.5.2, ADR limite-di-perdite-consecutive-del-flusso).

    Nothing given keeps the limit in force, none for a new flow; any part given replaces it, and the three numbers go
    together. `remove_limit` takes the whole limit away and prevails over the parts given with it.
    """

    max_consecutive_losses: int | None = None
    loss_window_hours: int | None = None
    block_minutes: int | None = None
    count_scope: str | None = None
    remove_limit: bool = False

    @classmethod
    def of(cls, limit: ConsecutiveLossLimit | None) -> ConsecutiveLossLimitRequest:
        """Every part given, so a strategy file brings it back as it was (R2.5.2)."""
        if limit is None:
            return cls()
        return cls(limit.max_consecutive_losses, limit.loss_window_hours, limit.block_minutes, limit.count_scope.value)

    def applied_to(self, limit: ConsecutiveLossLimit | None) -> ConsecutiveLossLimit | None:
        if self.remove_limit:
            return None
        given = ConsecutiveLossLimit.of(
            self.max_consecutive_losses, self.loss_window_hours, self.block_minutes, self.count_scope
        )
        return limit if given is None else given


@dataclass(frozen=True, slots=True)
class AssetUniverseRequest:
    """The choice of the assets the user gives: nothing given keeps the choice in force, the list for a new flow
    (R7.2.4, ADR universo-automatico-degli-asset-per-volume).

    `active` turns the universe on or back to the list; a parameter given turns it on too. A parameter not given keeps
    the value of the universe in force, the default for a new one.
    """

    active: bool | None = None
    size: int | None = None
    volume_days: int | None = None
    minimum_age_days: int | None = None

    def applied_to(self, universe: AssetUniverse | None) -> AssetUniverse | None:
        if self.active is False:
            return None
        if self.active is None and self._no_parameter:
            return universe
        current = universe or AssetUniverse()
        return AssetUniverse(
            _given(self.size, current.size),
            _given(self.volume_days, current.volume_days),
            _given(self.minimum_age_days, current.minimum_age_days),
        )

    @property
    def _no_parameter(self) -> bool:
        return self.size is None and self.volume_days is None and self.minimum_age_days is None


@dataclass(frozen=True, slots=True)
class StrategyRequest:
    """How the flow decides, as the user gives it: the kind and, for a classic flow, the strategy of the catalog, the
    parameters written as text and the preset it starts from (R7.1.1, ADR
    tipo-di-strategia-e-forza-relativa-deterministica).

    No kind is the discretionary kind; parameters not written take the values of the preset, or the defaults of the
    strategy.
    """

    kind: str | None = None
    classic_strategy: str | None = None
    parameters: Mapping[str, str | None] = field(default_factory=dict)
    preset: str | None = None

    @property
    def strategy_kind(self) -> StrategyKind:
        return StrategyKind.named(self.kind)

    def setup(self, current: ClassicStrategySetup | None = None) -> ClassicStrategySetup | None:
        """The classic strategy asked for, None for another kind. Changing a flow that already has the same strategy,
        the values written go over those in force, unless a preset is chosen again (R1.1.3).
        """
        if self.strategy_kind is not StrategyKind.CLASSIC:
            return None
        key = self.classic_strategy or (None if current is None else current.strategy_key)
        if key is None:
            raise ClassicStrategyRequiredError
        if current is None or current.strategy_key != key or self.preset is not None:
            return ClassicStrategySetup.of(key, self.parameters, self.preset)
        written = ClassicStrategySetup.of(key, self.parameters, current.preset)
        given = {parameter: written.values[parameter] for parameter in self.parameters}
        return ClassicStrategySetup(key, frozendict({**current.values, **given}), current.preset)


def model_of(models: ModelSettingsPort, name: str | None, parameters: Mapping[str, object]) -> ModelSelection:
    """The model of a discretionary flow with its parameters resolved; a discretionary flow requires one."""
    if name is None or not name.strip():
        raise ModelRequiredError
    return models.execute(name, parameters)


def agent_model(strategy: ClassicStrategySetup | None, resolve: Callable[[], ModelSelection]) -> ModelSelection | None:
    """A classic flow has no model: what it decides with is its strategy; any other flow resolves its own (R7.1.1)."""
    if strategy is not None:
        return None
    return resolve()


def sources_of(
    sources: SourceSettingsPort,
    strategy_sources: StrategySourcesPort,
    requests: Iterable[SourceRequest],
    strategy: ClassicStrategySetup | None,
) -> tuple[SourceSelection, ...]:
    """The sources of a classic flow are those its strategy activates, read-only; any other flow resolves those it
    asks for (R7.1.1).
    """
    if strategy is not None:
        return strategy_sources.execute(strategy.sources)
    return tuple(sources.execute(request.name, request.adapters) for request in requests)


class ExecutionParts(TypedDict):
    """The execution of a configuration and its wait, as the configuration names them."""

    execution: ExecutionMode
    limit_wait_minutes: int | None


@dataclass(frozen=True, slots=True)
class ExecutionRequest:
    """How the orders of the agent go to the exchange, as the user gives it; a part not given keeps the value it has,
    at market for a new flow (R1.5.6, ADR esecuzione-a-limite-nella-configurazione-del-flusso).

    The limit chosen without a wait takes four hours, the cycle interval when shorter; at market the wait is left out.
    """

    mode: ExecutionMode | None = None
    limit_wait_minutes: int | None = None

    def applied_to(
        self, mode: ExecutionMode, limit_wait_minutes: int | None, cycle_interval: CycleInterval
    ) -> ExecutionParts:
        chosen = _given(self.mode, mode)
        wait = chosen.wait_minutes(_given(self.limit_wait_minutes, limit_wait_minutes), cycle_interval)
        return ExecutionParts(execution=chosen, limit_wait_minutes=wait)


def _given[T](sent: T | None, current: T) -> T:
    return current if sent is None else sent


def _removable[T](sent: T | None, current: T | None, *, removed: bool) -> T | None:
    return None if removed else _given(sent, current)


@dataclass(frozen=True, slots=True)
class CreateFlowCommand:
    name: str
    account_id: UUID
    assets: tuple[str, ...]
    # None only for a flow that decides without a model (R7.1.1).
    model: str | None
    allocated_capital: Decimal
    max_leverage: int | None
    max_margin_exposure_percent: Decimal | None = None
    max_value_exposure_percent: Decimal | None = None
    # None: no overall limit on the sum of the open positions (R3.2.1).
    max_total_margin_exposure_percent: Decimal | None = None
    max_total_value_exposure_percent: Decimal | None = None
    model_parameters: Mapping[str, object] = field(default_factory=dict)
    sources: tuple[SourceRequest, ...] = ()
    instructions: str = ""
    cycle_minutes: int | None = None
    bring_to_minimum: bool = False
    # None keeps the default of the platform (R1.4.8).
    system_prompt: str | None = None
    # None: no maximum, the flow keeps trying at every cycle (R3.2.4).
    max_consecutive_failures: int | None = None
    # None: no maximum loss; the suspended openings resume by hand unless the user chooses the next day (R3.2.2).
    max_daily_loss_percent: Decimal | None = None
    max_drawdown_percent: Decimal | None = None
    openings_resume: OpeningsResume = OpeningsResume.MANUAL
    # None for the stop loss of the platform; no take profit unless given (R3.1.2).
    default_stop_loss_percent: Decimal | None = None
    default_take_profit_percent: Decimal | None = None
    # None for a flow without a minimum confidence (R3.1.4).
    minimum_confidence: int | None = None
    memory: MemoryRequest = field(default_factory=MemoryRequest)
    # Nothing given: no stop that follows the price (R5.5.1).
    trailing_stop: TrailingStopRequest = field(default_factory=TrailingStopRequest)
    # Nothing given: no block of the openings after consecutive losses (R5.5.2).
    consecutive_loss_limit: ConsecutiveLossLimitRequest = field(default_factory=ConsecutiveLossLimitRequest)
    # Nothing given: the agent sees the flow alone, never the other flows of its account (R5.5.5).
    account_exposure_for_agent: bool = False
    # Nothing given: the agent does not see the cost of opening and closing a position (R5.5.6).
    fees_for_agent: bool = False
    # Nothing given: at market (R1.5.6).
    execution: ExecutionRequest = field(default_factory=ExecutionRequest)
    # Nothing given: the agent closes a position only whole (R5.4.1).
    partial_close: bool = False
    # HH:MM UTC; nothing given: the cycles start from the start of the flow (R1.1.9).
    cycle_start_time: str | None = None
    # Nothing given: the assets are the list given; with the universe they are chosen at the first cycle (R7.2.4).
    asset_universe: AssetUniverseRequest = field(default_factory=AssetUniverseRequest)
    # Nothing given: a discretionary flow, deciding with the agent (R7.1.1).
    strategy: StrategyRequest = field(default_factory=StrategyRequest)


@dataclass(frozen=True, slots=True)
class FlowChecks:
    """What the other contexts say about a configuration: the account, the exchange, the model, the sources, and the
    sources a classic strategy activates (R7.1.1).
    """

    accounts: FlowAccountPorts
    markets: Mapping[str, MarketsPort]
    models: ModelSettingsPort
    sources: SourceSettingsPort
    strategy_sources: StrategySourcesPort


class CreateFlowUseCase:
    """Saves a new stopped flow whose whole configuration is valid, or refuses it with the reason (R1.1.1)."""

    def __init__(self, tenant_id: TenantId, flows: FlowRepositoryPort, checks: FlowChecks) -> None:
        self._tenant_id = tenant_id
        self._flows = flows
        self._checks = checks

    def execute(self, command: CreateFlowCommand) -> Flow:
        name = FlowName(command.name)
        self._require_free(name)
        configuration = self._configuration(command)
        exchange = self._checks.accounts.directory.exchange_of(command.account_id)
        require_tradable(self._checks.markets, exchange, configuration.assets)
        require_assets_free(command.account_id, configuration.assets, self._flows.list())
        free_capital = read_free_capital(self._flows, self._checks.accounts, command.account_id)
        free_capital.require_room_for(configuration.assigned_capital)
        flow = Flow.created(self._tenant_id, command.account_id, name, configuration)
        self._flows.add(flow)
        operations.info("flusso creato", extra={"flow_id": str(flow.id.value)})
        return flow

    def _require_free(self, name: FlowName) -> None:
        if self._flows.name_in_use(name):
            raise FlowNameInUseError

    def _configuration(self, command: CreateFlowCommand) -> FlowConfiguration:
        cycle_interval = CycleInterval.of(command.cycle_minutes)
        universe = command.asset_universe.applied_to(None)
        risk_limits = RiskLimits.of(
            command.max_leverage,
            command.max_margin_exposure_percent,
            command.max_value_exposure_percent,
            command.max_total_margin_exposure_percent,
            command.max_total_value_exposure_percent,
        )
        strategy = command.strategy.setup()
        return FlowConfiguration(
            version=FIRST_VERSION,
            # The universe chooses its assets at the first cycle: a list given with it is not taken (R7.2.4).
            assets=assets_of(command.assets) if universe is None else (),
            cycle_interval=cycle_interval,
            model=agent_model(strategy, lambda: model_of(self._checks.models, command.model, command.model_parameters)),
            sources=sources_of(self._checks.sources, self._checks.strategy_sources, command.sources, strategy),
            instructions=command.instructions.strip(),
            risk_limits=risk_limits,
            allocated_capital=command.allocated_capital,
            bring_to_minimum=command.bring_to_minimum,
            system_prompt=command.system_prompt,
            max_consecutive_failures=command.max_consecutive_failures,
            max_daily_loss_percent=command.max_daily_loss_percent,
            max_drawdown_percent=command.max_drawdown_percent,
            openings_resume=command.openings_resume,
            protection_defaults=ProtectionDefaults.of(
                command.default_stop_loss_percent, command.default_take_profit_percent
            ),
            minimum_confidence=MinimumConfidence.optional(command.minimum_confidence),
            memory=command.memory.applied_to(FlowMemory()),
            trailing_stop=command.trailing_stop.applied_to(TrailingStop()),
            consecutive_loss_limit=command.consecutive_loss_limit.applied_to(None),
            account_exposure_for_agent=command.account_exposure_for_agent,
            fees_for_agent=command.fees_for_agent,
            partial_close=command.partial_close,
            **command.execution.applied_to(ExecutionMode.MARKET, None, cycle_interval),
            cycle_start_time=CycleStartTime.optional(command.cycle_start_time),
            asset_universe=universe,
            strategy_kind=command.strategy.strategy_kind,
            classic_strategy=strategy,
        )

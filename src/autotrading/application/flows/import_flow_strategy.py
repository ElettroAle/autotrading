import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal

from autotrading.application.flows.create_flow import (
    ConsecutiveLossLimitRequest,
    ExecutionRequest,
    MemoryRequest,
    SourceRequest,
    StrategyRequest,
    TrailingStopRequest,
)
from autotrading.application.flows.errors import FlowNameInUseError
from autotrading.application.flows.ports import (
    FlowRepositoryPort,
    ModelSettingsPort,
    SourceSettingsPort,
    StrategySourcesPort,
)
from autotrading.domain.flows.classic_strategy_setup import ClassicStrategySetup
from autotrading.domain.flows.cycle_interval import CycleInterval
from autotrading.domain.flows.cycle_start_time import CycleStartTime
from autotrading.domain.flows.execution_mode import ExecutionMode
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_memory import FlowMemory
from autotrading.domain.flows.flow_name import FlowName
from autotrading.domain.flows.flow_strategy import FlowStrategy, strategy_model
from autotrading.domain.flows.minimum_confidence import MinimumConfidence
from autotrading.domain.flows.openings_resume import OpeningsResume
from autotrading.domain.flows.protection_defaults import ProtectionDefaults
from autotrading.domain.flows.risk_limits import RiskLimits
from autotrading.domain.flows.selections import ModelSelection, SourceSelection
from autotrading.domain.flows.trailing_stop import TrailingStop
from autotrading.domain.tenancy.tenant_id import TenantId

operations = logging.getLogger("autotrading.flows")


@dataclass(frozen=True, slots=True)
class ImportFlowStrategyCommand:
    """The name of the new flow and the strategy a file carries, where a missing part arrives empty."""

    name: str
    model: str | None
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
    system_prompt: str | None = None
    max_consecutive_failures: int | None = None
    max_daily_loss_percent: Decimal | None = None
    max_drawdown_percent: Decimal | None = None
    openings_resume: OpeningsResume = OpeningsResume.MANUAL
    default_stop_loss_percent: Decimal | None = None
    default_take_profit_percent: Decimal | None = None
    minimum_confidence: int | None = None
    memory: MemoryRequest = field(default_factory=MemoryRequest)
    trailing_stop: TrailingStopRequest = field(default_factory=TrailingStopRequest)
    consecutive_loss_limit: ConsecutiveLossLimitRequest = field(default_factory=ConsecutiveLossLimitRequest)
    account_exposure_for_agent: bool = False
    fees_for_agent: bool = False
    execution: ExecutionRequest = field(default_factory=ExecutionRequest)
    partial_close: bool = False
    cycle_start_time: str | None = None
    strategy: StrategyRequest = field(default_factory=StrategyRequest)


class ImportFlowStrategyUseCase:
    """Saves a draft with the strategy of a file, checked as a new flow is, or refuses the file (R2.5.2, ADR 0140).

    The draft starts at version 1 with no account, capital or assets, which the user assigns before starting it
    (ADR 0124). Nothing is saved until every part of the strategy is valid. A classic strategy brings no model and the
    sources it activates (R7.1.1).
    """

    def __init__(
        self,
        tenant_id: TenantId,
        flows: FlowRepositoryPort,
        models: ModelSettingsPort,
        sources: SourceSettingsPort,
        strategy_sources: StrategySourcesPort,
    ) -> None:
        self._tenant_id = tenant_id
        self._flows = flows
        self._models = models
        self._sources = sources
        self._strategy_sources = strategy_sources

    def execute(self, command: ImportFlowStrategyCommand) -> Flow:
        name = FlowName(command.name)
        self._require_free(name)
        draft = Flow.drafted(self._tenant_id, name, self._strategy(command))
        self._flows.add(draft)
        operations.info("strategia importata", extra={"flow_id": str(draft.id.value)})
        return draft

    def _require_free(self, name: FlowName) -> None:
        if self._flows.name_in_use(name):
            raise FlowNameInUseError

    def _strategy(self, command: ImportFlowStrategyCommand) -> FlowStrategy:
        cycle_interval = CycleInterval.of(command.cycle_minutes)
        risk_limits = RiskLimits.of(
            command.max_leverage,
            command.max_margin_exposure_percent,
            command.max_value_exposure_percent,
            command.max_total_margin_exposure_percent,
            command.max_total_value_exposure_percent,
        )
        strategy = command.strategy.setup()
        return FlowStrategy(
            cycle_interval=cycle_interval,
            model=self._model(command, strategy),
            sources=self._sources_of(command, strategy),
            instructions=command.instructions.strip(),
            risk_limits=risk_limits,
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
            strategy_kind=command.strategy.strategy_kind,
            classic_strategy=strategy,
        )

    def _model(
        self, command: ImportFlowStrategyCommand, strategy: ClassicStrategySetup | None
    ) -> ModelSelection | None:
        if strategy is not None:
            return None
        return self._models.execute(strategy_model(command.model), command.model_parameters)

    def _sources_of(
        self, command: ImportFlowStrategyCommand, strategy: ClassicStrategySetup | None
    ) -> tuple[SourceSelection, ...]:
        if strategy is not None:
            return self._strategy_sources.execute(strategy.sources)
        return tuple(self._sources.execute(source.name, source.adapters) for source in command.sources)

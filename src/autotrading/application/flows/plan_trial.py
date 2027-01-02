from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from autotrading.application.flows.errors import TrialAssetsRequiredError, TrialCapitalRequiredError
from autotrading.application.flows.ports import FlowRepositoryPort, StrategySourcesPort
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.trial import (
    DEFAULT_SLIPPAGE_PERCENT,
    Trial,
    TrialChanges,
    TrialId,
    TrialPeriod,
    TrialSubject,
    TrialTerms,
    trial_instants,
    trial_schedule,
)
from autotrading.domain.tenancy.tenant_id import TenantId


@dataclass(frozen=True, slots=True)
class PlanTrialCommand:
    """The trial asked for: the flow, the period, the changes only for the trial, and the virtual capital and
    slippage, the capital of the flow and 0.1% unless given (R4.2.1).
    """

    flow_id: UUID
    since: datetime
    until: datetime
    changes: TrialChanges = field(default_factory=TrialChanges)
    capital: Decimal | None = None
    slippage_percent: Decimal | None = None


@dataclass(frozen=True, slots=True)
class TrialPlanner:
    """Whose trials are planned and when: the tenant of the request, its flows, the sources of the strategies and the
    clock.
    """

    tenant_id: TenantId
    flows: FlowRepositoryPort
    strategy_sources: StrategySourcesPort
    clock: Callable[[], datetime]


class PlanTrialUseCase:
    """The trial a request would start, checked and not saved: nothing of the flow is written (R4.2.1, R4.2.2)."""

    def __init__(self, planner: TrialPlanner) -> None:
        self._planner = planner

    def execute(self, command: PlanTrialCommand) -> Trial:
        flow = self._planner.flows.get(FlowId(command.flow_id))
        now = self._planner.clock()
        period = TrialPeriod(command.since, command.until)
        period.check(now)
        terms = self._terms(flow, command)
        setup = command.changes.setup(flow.configuration)
        sources = self._planner.strategy_sources.execute(setup.sources)
        configuration = command.changes.configuration(flow.configuration, sources, terms.capital)
        if configuration.assets_required and not configuration.assets:
            raise TrialAssetsRequiredError
        schedule = trial_schedule(configuration, period)
        return Trial(
            TrialId.new(),
            self._planner.tenant_id,
            TrialSubject(flow.id, flow.name.value, configuration.version),
            command.changes,
            period,
            terms,
            configuration.cycle_interval.minutes,
            len(trial_instants(schedule, period)),
            now,
        )

    @staticmethod
    def _terms(flow: Flow, command: PlanTrialCommand) -> TrialTerms:
        capital = flow.configuration.allocated_capital if command.capital is None else command.capital
        if capital is None:
            raise TrialCapitalRequiredError
        slippage = DEFAULT_SLIPPAGE_PERCENT if command.slippage_percent is None else command.slippage_percent
        return TrialTerms(capital, slippage)

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from autotrading.application.flows.configure_trial import ConfigureTrialCommand, ConfigureTrialUseCase
from autotrading.application.flows.cycle_graph import CompletedCycle, CycleGraph, FailedCycle, PlannedCycle
from autotrading.application.flows.load_trial_history import LoadTrialHistoryCommand, LoadTrialHistoryUseCase
from autotrading.application.flows.ports import (
    CycleContext,
    CycleDecisions,
    CycleFlowReaderPort,
    FlowRepositoryPort,
    StrategyContext,
    StrategyDecisions,
    TrialExchangePort,
    TrialLedgerPort,
    TrialMemoryPort,
    TrialRepositoryPort,
)
from autotrading.application.flows.read_cycle_flow import ReadCycleFlowCommand
from autotrading.application.flows.trial_world import TrialFlow
from autotrading.domain.errors import AutotradingError
from autotrading.domain.flows.closed_position import ClosedPosition
from autotrading.domain.flows.cycle_flow import CycleFlow
from autotrading.domain.flows.cycle_order import CycleOrder
from autotrading.domain.flows.cycle_record import CycleOutcome, CycleRecord
from autotrading.domain.flows.cycle_schedule import CycleSchedule
from autotrading.domain.flows.cycle_step import CycleStep
from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_configuration import FlowConfiguration
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.flow_name import FlowName
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.source_data import SourceData
from autotrading.domain.flows.trial import (
    BENCHMARK_ASSET,
    Trial,
    TrialId,
    TrialStatus,
    trial_instants,
    trial_schedule,
)
from autotrading.domain.flows.trial_history import TrialHistory
from autotrading.domain.flows.trial_results import TrialCycle, TrialEquity, TrialStep

operations = logging.getLogger("autotrading.trials")

TODAY_RULES = "commissioni e dimensioni minime sono quelle di oggi dell'exchange"
UNLISTED_ASSETS = "l'universo automatico è scelto fra gli asset quotati oggi: mancano quelli non più quotati"
RECORDED_STEPS = (CycleStep.RISK_CHECK, CycleStep.ORDER_EXECUTION)


type TrialGraph = CycleGraph[
    CycleFlow,
    tuple[SourceData, ...],
    CycleContext | StrategyContext,
    CycleDecisions | StrategyDecisions,
    CycleOrder,
    object,
]


@dataclass(frozen=True, slots=True)
class TrialSimulation:
    """The simulated world of one trial, composed on its configuration and its past market: the graph of the cycle, the
    exchange, the reading of its flow and the equities its loss thresholds are measured from.
    """

    graph: TrialGraph
    exchange: TrialExchangePort
    read_flow: CycleFlowReaderPort
    ledger: TrialLedgerPort
    memory: TrialMemoryPort


@dataclass(frozen=True, slots=True)
class TrialSetup:
    """What a trial is run on: the synthetic flow, its past market and the schedule of its cycles."""

    trial: Trial
    flow: TrialFlow
    history: TrialHistory
    schedule: CycleSchedule


@dataclass(frozen=True, slots=True)
class TrialRunServices:
    """The flows of the tenant, what makes a trial's configuration, the past market and the simulation of each trial."""

    flows: FlowRepositoryPort
    configure: ConfigureTrialUseCase
    history: LoadTrialHistoryUseCase
    simulate: Callable[[TrialSetup], TrialSimulation]
    clock: Callable[[], datetime]
    currency: str


class RunTrialUseCase:
    """Runs a queued trial, cycle after cycle, saving each one as it goes: nothing of the flow is written (R4.2.1,
    ADR coda-delle-prove-nel-worker). A trial cancelled or deleted meanwhile stops; what it simulated stays.
    """

    def __init__(self, trials: TrialRepositoryPort, services: TrialRunServices) -> None:
        self._trials = trials
        self._services = services

    def execute(self, trial_id: UUID) -> None:
        trial = self._trials.get(TrialId(trial_id))
        if not self._trials.start(trial.id, trial.cycles_total, self._services.clock()):
            return
        notes: tuple[str, ...] = (TODAY_RULES,)
        try:
            setup = self._setup(trial)
            if setup.flow.flow.configuration.asset_universe is not None:
                notes = (*notes, UNLISTED_ASSETS)
            if not self._simulated(setup):
                return
        except AutotradingError as error:
            operations.warning("prova fallita", extra={"trial_id": str(trial.id.value)}, exc_info=True)
            self._trials.finish(trial.id, TrialStatus.FAILED, self._services.clock(), notes, str(error))
            return
        self._trials.finish(trial.id, TrialStatus.COMPLETED, self._services.clock(), notes)

    def _setup(self, trial: Trial) -> TrialSetup:
        saved = self._services.flows.version(trial.subject.flow_id, trial.subject.version)
        configuration = self._services.configure.execute(
            ConfigureTrialCommand(saved, trial.changes, trial.terms.capital)
        )
        schedule = trial_schedule(configuration, trial.period)
        history = self._services.history.execute(LoadTrialHistoryCommand(configuration, trial.period, schedule))
        flow = TrialFlow(_synthetic_flow(trial, configuration), self._services.currency, trial.period.since)
        return TrialSetup(trial, flow, history, schedule)

    def _simulated(self, setup: TrialSetup) -> bool:
        """Every cycle of the period, then the market up to its end; False when the trial runs no more."""
        simulation = self._services.simulate(setup)
        trial, schedule = setup.trial, setup.schedule
        closed = 0
        for done, planned_at in enumerate(trial_instants(schedule, trial.period), start=1):
            simulation.exchange.advance(planned_at)
            cycle = PlannedCycle(trial.id.value, schedule, planned_at)
            result = simulation.graph.run(cycle, planned_at)
            if isinstance(result, CompletedCycle):
                simulation.memory.remember(planned_at, result.record.decisions)
            closed, step = self._step(setup, simulation, (planned_at, done, closed), _trial_cycle(result))
            if not self._trials.record(trial.id, step):
                return False
            # A failed call is a failed cycle and the trial goes on; an error no later cycle would get past ends it.
            if isinstance(result, FailedCycle) and result.error.permanent:
                raise result.error
        simulation.exchange.advance(trial.period.until)
        _, last = self._step(setup, simulation, (trial.period.until, trial.cycles_total, closed), None)
        return self._trials.record(trial.id, last)

    def _step(
        self,
        setup: TrialSetup,
        simulation: TrialSimulation,
        progress: tuple[datetime, int, int],
        cycle: TrialCycle | None,
    ) -> tuple[int, TrialStep]:
        at, done, recorded = progress
        state = simulation.read_flow.execute(ReadCycleFlowCommand(setup.flow.flow.id, at, reconciled=False))
        snapshot = EquitySnapshot.of_state(at, state.attributed)
        simulation.ledger.record(snapshot)
        positions: tuple[ClosedPosition, ...] = simulation.exchange.closed()
        equity = TrialEquity(snapshot, _benchmark_value(setup, at))
        return len(positions), TrialStep(cycle, equity, positions[recorded:], done)


def _synthetic_flow(trial: Trial, configuration: FlowConfiguration) -> Flow:
    """A flow of its own for the simulation: its identifier is the trial's, and no account of the tenant is its."""
    return Flow(
        FlowId(trial.id.value),
        trial.tenant_id,
        trial.id.value,
        FlowName(trial.subject.flow_name),
        FlowStatus.ACTIVE,
        configuration,
    )


def _benchmark_value(setup: TrialSetup, at: datetime) -> Decimal | None:
    """What the virtual capital would be worth only holding the benchmark from the start of the period."""
    held = setup.history.of(BENCHMARK_ASSET)
    if held is None:
        return None
    first, now = held.next_open(setup.trial.period.since), held.next_open(at)
    if first is None or now is None:
        return None
    return setup.trial.terms.capital * now / first


def _trial_cycle(result: CompletedCycle | FailedCycle) -> TrialCycle:
    record: CycleRecord = result.record
    documents = {
        document.step.name.lower(): document.content for document in record.documents if document.step in RECORDED_STEPS
    }
    failure = None if record.outcome is CycleOutcome.COMPLETED or record.failure is None else record.failure.message
    return TrialCycle(
        record.planned_at,
        record.outcome,
        record.decisions,
        documents,
        failure,
        record.cost,
        record.call_without_usage,
    )

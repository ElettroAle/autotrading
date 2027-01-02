import logging
import operator
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Annotated, TypedDict
from uuid import UUID

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from autotrading.application.flows.ports import (
    AgentPort,
    CallAnswered,
    CallFailed,
    CallOutcome,
    ConcurrentCallsPort,
    ContextPort,
    CycleCheckpointsPort,
    CycleEndPort,
    CycleJournalPort,
    CycleRepositoryPort,
    CycleStartPort,
    ExecutionsAfterCloses,
    FailedModelCall,
    FlowSnapshot,
    OpeningsAfterClosesPort,
    OrderPort,
    RiskPort,
    RiskReview,
    SourcePort,
    SourceReading,
    SourceRequest,
)
from autotrading.application.flows.transient_retry import TransientRetry
from autotrading.domain.errors import AutotradingError
from autotrading.domain.flows.call_cost import CallCost
from autotrading.domain.flows.cycle_record import (
    AbsentSource,
    CycleFailure,
    CycleOutcome,
    CycleRecord,
    FailedAttempt,
    StepDocument,
)
from autotrading.domain.flows.cycle_schedule import CycleSchedule, delay_seconds
from autotrading.domain.flows.cycle_step import CycleStep
from autotrading.domain.flows.cycle_trigger import CycleTrigger
from autotrading.domain.flows.memory_entry import AssetMemory
from autotrading.domain.flows.recorded_decision import RecordedDecision
from autotrading.domain.flows.selections import ActiveSource

operations = logging.getLogger("autotrading.cycles")

# Where a cycle keeps its checkpoints: any checkpointer of LangGraph, in memory for the tests, in PostgreSQL in the
# worker.
type GraphCheckpoints = CycleCheckpointsPort[BaseCheckpointSaver[str]]


class VolatileCycleCheckpoints:
    """The checkpoints of the cycles of a trial, kept in memory for one cycle: a trial interrupted starts again from
    the start (ADR la-prova-esegue-il-grafo-del-ciclo-con-porte-simulate).
    """

    def thread(self, flow_id: UUID, planned_at: datetime) -> str:
        return f"{flow_id}:{planned_at.isoformat()}"

    def opened(self) -> AbstractContextManager[BaseCheckpointSaver[str]]:
        return nullcontext(InMemorySaver())


def real_seconds(wait: timedelta) -> float:
    return wait.total_seconds()


@dataclass(frozen=True, slots=True)
class CycleSteps[S = object, D = object, C = object, A = object, O = object, E = object]:
    """The other contexts behind the nodes of the cycle, each through a port of its own (ADR 0041, ADR 0104).

    What one node hands to the next has the type the composition root binds: the state of the flow, the data of the
    sources, the context, the decisions, the approved orders and their executions (ADR 0082). The sources are asked
    through the concurrent calls, so a source that does not answer within the wait of the cycle is left behind. The
    openings that wait for the closes go after the orders: those of the reversals (R1.4.10) and those of a cycle with
    an approved close (ADR aperture-controllate-dopo-le-chiusure-del-ciclo).
    """

    start: CycleStartPort[S]
    sources: SourcePort[S, D]
    calls: ConcurrentCallsPort
    context: ContextPort[S, D, C]
    agent: AgentPort[C, A]
    risk: RiskPort[S, A, O]
    orders: OrderPort[O, E]
    openings_after_closes: OpeningsAfterClosesPort[O, E]
    end: CycleEndPort[S, E]
    journal: CycleJournalPort


@dataclass(frozen=True, slots=True)
class PlannedCycle:
    flow_id: UUID
    schedule: CycleSchedule
    planned_at: datetime
    trigger: CycleTrigger = CycleTrigger.SCHEDULED


@dataclass(frozen=True, slots=True)
class CompletedCycle[S = object]:
    """A cycle that ran every node: its record and the state of the flow at its end."""

    record: CycleRecord
    state: S


@dataclass(frozen=True, slots=True)
class FailedCycle[S = object]:
    """A cycle stopped by an error: its record, with the steps done before, the error that stopped it and the last
    state of the flow it read, None when it failed reading the first one.
    """

    record: CycleRecord
    error: AutotradingError
    state: S | None = None


class CycleState[S = object, D = object, C = object, A = object, O = object, E = object](TypedDict, total=False):
    """What the nodes of a cycle hand one another, kept by the checkpointer after every node (ADR 0104).

    The readings and the absent sources come from the source nodes running together; the steps done and their
    documents grow node after node.
    """

    started_at: datetime
    snapshot: FlowSnapshot[S]
    ended: S
    readings: Annotated[list[SourceReading[D]], operator.add]
    absent: Annotated[list[AbsentSource], operator.add]
    context: C
    memory: tuple[AssetMemory, ...] | None
    decisions: A
    cost: CallCost | None
    model_attempts: int | None
    recorded_decisions: tuple[RecordedDecision, ...]
    review: RiskReview[O]
    executions: Sequence[E]
    steps: Annotated[list[CycleStep], operator.add]
    documents: Annotated[list[StepDocument], operator.add]
    record: CycleRecord


class SourceTask[S = object](TypedDict):
    """What one source node receives: the adapter of the source to ask and the state of the flow it asks with."""

    source: ActiveSource
    snapshot: FlowSnapshot[S]


def recorded(cycles: CycleRepositoryPort, record: CycleRecord) -> CycleRecord:
    cycles.record(record)
    operations.info(
        "ciclo registrato",
        extra={"flow_id": str(record.flow_id), "planned_at": record.planned_at.isoformat(), "outcome": record.outcome},
    )
    return record


class CycleGraph[S = object, D = object, C = object, A = object, O = object, E = object]:
    """The decision cycle of a flow as a LangGraph graph (docs/architecture.md §5, ADR 0104).

    START → load_state → one source node for each adapter of each active source, together → collect_sources →
    compose_context → decide → risk_filter → execute → open_after_closes, only with openings waiting for the closes →
    update_ledger → persist → END.
    Every node calls the port of its step; the checkpointer keeps the state after each node, so a cycle resumes from
    the last node done.
    The two executions of a cycle with openings after its closes are one step of its record (ADR
    inversione-in-due-passi-nel-ciclo, ADR aperture-controllate-dopo-le-chiusure-del-ciclo).

    A temporary error of the port of a step is retried in the same cycle by the one policy of the cycle (ADR
    errori-temporanei-ritentati-in-ogni-passo-del-ciclo): the sources stay absent instead (R1.2.5), the model has its
    own attempts (ADR tentativi-del-modello-registrati-nel-ciclo), and the orders are sent again one by one by the
    orders context, never the whole step, so an order executed is never sent twice. Every failed attempt of a run goes
    in its record. No new attempt starts beyond half the interval of the flow from the planned instant of the cycle
    (ADR ritentativo-del-ciclo-entro-meta-dell-intervallo).
    """

    def __init__(
        self,
        steps: CycleSteps[S, D, C, A, O, E],
        cycles: CycleRepositoryPort,
        checkpoints: GraphCheckpoints,
        retry: TransientRetry,
        seconds_of: Callable[[timedelta], float] = real_seconds,
    ) -> None:
        self._steps = steps
        self._cycles = cycles
        self._checkpoints = checkpoints
        self._retry = retry
        # The tests compress time; the cycle waits for real seconds.
        self._seconds_of = seconds_of

    def run(self, cycle: PlannedCycle, started_at: datetime) -> CompletedCycle[S] | FailedCycle[S]:
        """Runs the cycle from its start, or resumes it from the last node done when it has a checkpoint."""
        self._retry.limit_to(cycle.schedule.retry_limit(cycle.planned_at))
        thread = self._checkpoints.thread(cycle.flow_id, cycle.planned_at)
        # The attempts that failed in this run, whichever node they belong to: a list of its own for every run.
        failed: list[FailedAttempt] = []
        with self._checkpoints.opened() as checkpointer:
            graph = self._graph(cycle, failed).compile(checkpointer=checkpointer)
            unfinished = bool(graph.get_state({"configurable": {"thread_id": thread}}).next)
            start: CycleState[S, D, C, A, O, E] | None = None if unfinished else {"started_at": started_at}
            # The state after every node: when a node fails, the last one is what the steps before it produced.
            state: CycleState[S, D, C, A, O, E] = {"started_at": started_at}
            try:
                for part in graph.stream(
                    start, {"configurable": {"thread_id": thread}}, stream_mode="values", version="v2"
                ):
                    if part["type"] == "values":
                        state = part["data"]
            except AutotradingError as error:
                return FailedCycle(self._failed_record(cycle, state, error, failed), error, _last_state(state))
        return CompletedCycle(state["record"], state["ended"])

    def _graph(self, cycle: PlannedCycle, failed: list[FailedAttempt]) -> StateGraph[CycleState[S, D, C, A, O, E]]:
        graph: StateGraph[CycleState[S, D, C, A, O, E]] = StateGraph(CycleState)
        # The flow comes first.
        graph.add_node("load_state", lambda state: self._load_state(cycle, failed))  # noqa: ARG005
        graph.add_node("source", lambda task: self._source(cycle, task), input_schema=SourceTask)
        graph.add_node("collect_sources", self._collect_sources)
        graph.add_node("compose_context", lambda state: self._compose_context(cycle, state, failed))
        graph.add_node("decide", lambda state: self._decide(cycle, state))
        graph.add_node("risk_filter", lambda state: self._risk_filter(cycle, state, failed))
        graph.add_node("execute", lambda state: self._execute(cycle, state, failed))
        graph.add_node("open_after_closes", lambda state: self._open_after_closes(cycle, state, failed))
        graph.add_node("update_ledger", lambda state: self._update_ledger(cycle, state, failed))
        graph.add_node("persist", lambda state: self._persist(cycle, state, failed))
        graph.add_edge(START, "load_state")
        graph.add_conditional_edges("load_state", _active_sources, ["source", "collect_sources"])
        graph.add_edge("source", "collect_sources")
        graph.add_edge("collect_sources", "compose_context")
        graph.add_edge("compose_context", "decide")
        graph.add_edge("decide", "risk_filter")
        graph.add_edge("risk_filter", "execute")
        graph.add_conditional_edges("execute", _opening_after_closes, ["open_after_closes", "update_ledger"])
        graph.add_edge("open_after_closes", "update_ledger")
        graph.add_edge("update_ledger", "persist")
        graph.add_edge("persist", END)
        return graph

    def _load_state(self, cycle: PlannedCycle, failed: list[FailedAttempt]) -> CycleState[S, D, C, A, O, E]:
        snapshot = self._retried(
            CycleStep.READ_FLOW_STATE,
            lambda: self._steps.start.execute(cycle.flow_id, cycle.schedule.anchor, cycle.planned_at),
            failed,
        )
        return {"snapshot": snapshot, **self._done(CycleStep.READ_FLOW_STATE, snapshot.state)}

    def _source(self, cycle: PlannedCycle, task: SourceTask[S]) -> CycleState[S, D, C, A, O, E]:
        source = task["source"]
        request = SourceRequest(cycle.flow_id, cycle.planned_at, task["snapshot"])
        wait = cycle.schedule.source_wait
        outcomes = self._steps.calls.call_all(
            {source.label: lambda: self._steps.sources.execute(request, source)}, self._seconds_of(wait)
        )
        result = _result_of(source, outcomes[source.label], wait)
        if isinstance(result, AbsentSource):
            return {"absent": [result]}
        return {"readings": [result]}

    def _collect_sources(self, state: CycleState[S, D, C, A, O, E]) -> CycleState[S, D, C, A, O, E]:
        return self._done(CycleStep.COLLECT_SOURCES, state.get("readings", []))

    def _compose_context(
        self, cycle: PlannedCycle, state: CycleState[S, D, C, A, O, E], failed: list[FailedAttempt]
    ) -> CycleState[S, D, C, A, O, E]:
        readings, absent = state.get("readings", []), state.get("absent", [])
        context = self._retried(
            CycleStep.COMPOSE_CONTEXT,
            lambda: self._steps.context.execute(cycle.flow_id, state["snapshot"], readings, absent),
            failed,
        )
        memory = self._steps.journal.received_memory(context)
        return {"context": context, "memory": memory, **self._done(CycleStep.COMPOSE_CONTEXT, context)}

    def _decide(self, cycle: PlannedCycle, state: CycleState[S, D, C, A, O, E]) -> CycleState[S, D, C, A, O, E]:
        decisions = self._steps.agent.execute(cycle.flow_id, state["context"])
        cost = self._steps.journal.call_cost(decisions)
        attempts = self._steps.journal.call_attempts(decisions)
        recorded_decisions = self._steps.journal.recorded_decisions(decisions)
        return {
            "decisions": decisions,
            "cost": cost,
            "model_attempts": attempts,
            "recorded_decisions": recorded_decisions,
            **self._done(CycleStep.AGENT_DECISION, decisions),
        }

    def _risk_filter(
        self, cycle: PlannedCycle, state: CycleState[S, D, C, A, O, E], failed: list[FailedAttempt]
    ) -> CycleState[S, D, C, A, O, E]:
        review = self._retried(
            CycleStep.RISK_CHECK,
            lambda: self._steps.risk.execute(cycle.flow_id, state["snapshot"], state["decisions"]),
            failed,
        )
        return {"review": review, **self._done(CycleStep.RISK_CHECK, review)}

    def _execute(
        self, cycle: PlannedCycle, state: CycleState[S, D, C, A, O, E], failed: list[FailedAttempt]
    ) -> CycleState[S, D, C, A, O, E]:
        review = state["review"]
        executions = self._steps.orders.execute(cycle.flow_id, cycle.planned_at, review.orders)
        failed.extend(self._steps.journal.failed_attempts(CycleStep.ORDER_EXECUTION, executions))
        if review.opens_after_closes:
            # The execution of the orders is done when the openings after the closes are sent too.
            return {"executions": executions}
        return {"executions": executions, **self._done(CycleStep.ORDER_EXECUTION, executions)}

    def _open_after_closes(
        self, cycle: PlannedCycle, state: CycleState[S, D, C, A, O, E], failed: list[FailedAttempt]
    ) -> CycleState[S, D, C, A, O, E]:
        after = self._steps.openings_after_closes.execute(
            cycle.flow_id, cycle.planned_at, cycle.schedule.anchor, state["review"]
        )
        failed.extend(after.failed_attempts)
        failed.extend(self._steps.journal.failed_attempts(CycleStep.ORDER_EXECUTION, after.executions))
        executed = ExecutionsAfterCloses((*state["executions"], *after.executions), after.openings, after.liquidity)
        return {"executions": executed.executions, **self._done(CycleStep.ORDER_EXECUTION, executed)}

    def _update_ledger(
        self, cycle: PlannedCycle, state: CycleState[S, D, C, A, O, E], failed: list[FailedAttempt]
    ) -> CycleState[S, D, C, A, O, E]:
        updated = self._retried(
            CycleStep.UPDATE_FLOW_STATE,
            lambda: self._steps.end.execute(cycle.flow_id, cycle.schedule.anchor, state["executions"]),
            failed,
        )
        return {"ended": updated, **self._done(CycleStep.UPDATE_FLOW_STATE, updated)}

    def _persist(
        self, cycle: PlannedCycle, state: CycleState[S, D, C, A, O, E], failed: list[FailedAttempt]
    ) -> CycleState[S, D, C, A, O, E]:
        steps = [*state["steps"], CycleStep.RECORD_CYCLE]
        record = replace(_record_of(cycle, state, CycleOutcome.COMPLETED, steps), failed_attempts=tuple(failed))
        return {"record": recorded(self._cycles, record)}

    def _retried[T](self, step: CycleStep, call: Callable[[], T], failed: list[FailedAttempt]) -> T:
        return self._retry.run(call, lambda attempt, error: failed.append(FailedAttempt.of(step, attempt, error)))

    def _done(self, step: CycleStep, result: object) -> CycleState[S, D, C, A, O, E]:
        return {"steps": [step], "documents": [StepDocument(step, self._steps.journal.describe(step, result))]}

    def _failed_record(
        self,
        cycle: PlannedCycle,
        state: CycleState[S, D, C, A, O, E],
        error: AutotradingError,
        attempts: list[FailedAttempt],
    ) -> CycleRecord:
        """A decision that failed after its call went out keeps the call, which the provider may have charged (R1.4.6,
        ADR costo-della-decisione-fallita-nel-registro-del-ciclo).
        """
        done = state.get("steps", [])
        # The nodes run in the order of the steps: the failed step is the first one not done.
        failed = next(step for step in CycleStep if step not in done)
        failure = CycleFailure(failed, type(error).__name__, str(error))
        record = replace(_record_of(cycle, state, CycleOutcome.FAILED, done, failure), failed_attempts=tuple(attempts))
        if failed is not CycleStep.AGENT_DECISION:
            return record
        return _with_call(record, self._steps.journal.failed_call(error))


def _active_sources[S](state: CycleState[S]) -> list[Send] | str:
    snapshot = state["snapshot"]
    if not snapshot.sources:
        return "collect_sources"
    return [Send("source", SourceTask(source=source, snapshot=snapshot)) for source in snapshot.sources]


def _opening_after_closes[S](state: CycleState[S]) -> str:
    return "open_after_closes" if state["review"].opens_after_closes else "update_ledger"


def _result_of[D](source: ActiveSource, outcome: CallOutcome[D], wait: timedelta) -> SourceReading[D] | AbsentSource:
    if isinstance(outcome, CallAnswered):
        return SourceReading(source.label, outcome.value)
    if isinstance(outcome, CallFailed):
        return AbsentSource(source.source, str(outcome.error), source.adapter)
    return AbsentSource(source.source, f"nessuna risposta entro {int(wait.total_seconds())} secondi", source.adapter)


def _last_state[S, D, C, A, O, E](state: CycleState[S, D, C, A, O, E]) -> S | None:
    if "ended" in state:
        return state["ended"]
    if "snapshot" in state:
        return state["snapshot"].state
    return None


def _with_call(record: CycleRecord, call: FailedModelCall | None) -> CycleRecord:
    if call is None:
        return record
    return replace(
        record, cost=call.cost, call_without_usage=call.sent and call.cost is None, model_attempts=call.attempts
    )


def _record_of[S, D, C, A, O, E](
    cycle: PlannedCycle,
    state: CycleState[S, D, C, A, O, E],
    outcome: CycleOutcome,
    steps: Sequence[CycleStep],
    failure: CycleFailure | None = None,
) -> CycleRecord:
    started_at = state["started_at"]
    return CycleRecord(
        flow_id=cycle.flow_id,
        planned_at=cycle.planned_at,
        outcome=outcome,
        started_at=started_at,
        delay_seconds=delay_seconds(cycle.planned_at, started_at),
        steps=tuple(steps),
        absent_sources=tuple(state.get("absent", [])),
        failure=failure,
        documents=tuple(state.get("documents", [])),
        cost=state.get("cost"),
        model_attempts=state.get("model_attempts"),
        decisions=tuple(state.get("recorded_decisions", ())),
        trigger=cycle.trigger,
        memory=_memory_of(state.get("memory")),
    )


def _memory_of(memory: Sequence[AssetMemory] | None) -> tuple[AssetMemory, ...] | None:
    """The memory as the cycle composed it: the checkpointer gives its tuples back as lists."""
    if memory is None:
        return None
    return tuple(
        AssetMemory(each.asset, tuple(each.entries), tuple(each.summary), tuple(each.other_assets)) for each in memory
    )

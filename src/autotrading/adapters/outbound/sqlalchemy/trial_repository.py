from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import datetime
from typing import NotRequired, TypedDict, cast

from sqlalchemy import Connection, Engine, RowMapping, delete, func, insert, or_, select, update

from autotrading.adapters.outbound.sqlalchemy.closed_position_repository import position_of, row_of
from autotrading.adapters.outbound.sqlalchemy.tables import trial_cycles, trial_equity, trial_positions, trials
from autotrading.application.flows.errors import TrialNotCancellableError, TrialNotFoundError
from autotrading.application.tenancy.errors import CrossTenantAccessError
from autotrading.domain.flows.call_cost import CallCost
from autotrading.domain.flows.cycle_record import CycleOutcome
from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.flow_cost import CycleCost
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.recorded_decision import RecordedDecision
from autotrading.domain.flows.trial import (
    Trial,
    TrialChanges,
    TrialId,
    TrialPeriod,
    TrialStatus,
    TrialSubject,
    TrialTerms,
)
from autotrading.domain.flows.trial_results import TrialCycle, TrialEquity, TrialResults, TrialStep
from autotrading.domain.tenancy.tenant_id import TenantId


class _Changes(TypedDict):
    classic_strategy: str | None
    parameters: Mapping[str, str | None]
    preset: str | None
    assets: list[str] | None
    # Absent in the trials asked before the discretionary ones.
    model: NotRequired[str | None]
    instructions: NotRequired[str | None]


class _Decision(TypedDict):
    asset: str
    action: str
    direction: str | None
    confidence: int | None
    reasoning: str
    motive: str | None
    invalidation: str | None


class SqlAlchemyTrialRepositoryAdapter:
    """The trials of one tenant under row level security. A step and every change of status hold the row of the trial,
    so a trial cancelled or deleted while it runs takes nothing more (ADR coda-delle-prove-nel-worker).
    """

    def __init__(self, engine: Engine, tenant_id: TenantId) -> None:
        self._engine = engine
        self._tenant_id = tenant_id

    def add(self, trial: Trial) -> None:
        if trial.tenant_id != self._tenant_id:
            raise CrossTenantAccessError
        with self._transaction() as connection:
            connection.execute(insert(trials).values(_row_of(trial)))

    def get(self, trial_id: TrialId) -> Trial:
        with self._transaction() as connection:
            return _trial_of(self._found(connection, trial_id))

    def list(self) -> tuple[Trial, ...]:
        query = select(trials).order_by(trials.c.requested_at.desc(), trials.c.id)
        with self._transaction() as connection:
            return tuple(_trial_of(row) for row in connection.execute(query).mappings())

    def cancel(self, trial_id: TrialId, at: datetime) -> Trial:
        with self._transaction() as connection:
            trial = _trial_of(self._found(connection, trial_id, locked=True))
            if not trial.status.open:
                raise TrialNotCancellableError(trial.status.value)
            self._change(connection, trial_id, status=_name(TrialStatus.CANCELLED), finished_at=at)
            return _trial_of(self._found(connection, trial_id))

    def delete(self, trial_id: TrialId) -> None:
        with self._transaction() as connection:
            self._found(connection, trial_id, locked=True)
            connection.execute(delete(trials).where(trials.c.id == trial_id.value))

    def next_queued(self) -> Trial | None:
        query = (
            select(trials)
            .where(trials.c.status == _name(TrialStatus.QUEUED))
            .order_by(trials.c.requested_at, trials.c.id)
            .limit(1)
        )
        with self._transaction() as connection:
            row = connection.execute(query).mappings().first()
        return None if row is None else _trial_of(row)

    def start(self, trial_id: TrialId, cycles_total: int, at: datetime) -> bool:
        statement = (
            update(trials)
            .where(trials.c.id == trial_id.value, trials.c.status == _name(TrialStatus.QUEUED))
            .values(status=_name(TrialStatus.RUNNING), cycles_total=cycles_total, started_at=at)
        )
        with self._transaction() as connection:
            return connection.execute(statement).rowcount == 1

    def record(self, trial_id: TrialId, step: TrialStep) -> bool:
        with self._transaction() as connection:
            if not self._running(connection, trial_id):
                return False
            owner = {"trial_id": trial_id.value, "tenant_id": self._tenant_id.value}
            if step.cycle is not None:
                connection.execute(insert(trial_cycles).values(**owner, **_cycle_row(step.cycle)))
            connection.execute(insert(trial_equity).values(**owner, **_equity_row(step.equity)))
            if step.closed:
                connection.execute(insert(trial_positions), [{**row_of(position), **owner} for position in step.closed])
            self._change(connection, trial_id, cycles_done=step.cycles_done)
        return True

    def finish(
        self, trial_id: TrialId, status: TrialStatus, at: datetime, notes: tuple[str, ...], failure: str | None = None
    ) -> None:
        with self._transaction() as connection:
            if self._running(connection, trial_id):
                self._change(
                    connection,
                    trial_id,
                    status=_name(status),
                    finished_at=at,
                    notes=list(notes),
                    error=failure,
                )

    def requeue_running(self) -> None:
        running = trials.c.status == _name(TrialStatus.RUNNING)
        with self._transaction() as connection:
            ids = connection.execute(select(trials.c.id).where(running).with_for_update()).scalars().all()
            for table in (trial_cycles, trial_equity, trial_positions):
                connection.execute(delete(table).where(table.c.trial_id.in_(ids)))
            connection.execute(
                update(trials)
                .where(trials.c.id.in_(ids))
                .values(status=_name(TrialStatus.QUEUED), cycles_done=0, started_at=None)
            )

    def results(self, trial_id: TrialId) -> TrialResults:
        points = (
            select(trial_equity).where(trial_equity.c.trial_id == trial_id.value).order_by(trial_equity.c.planned_at)
        )
        closed = (
            select(trial_positions).where(trial_positions.c.trial_id == trial_id.value).order_by(trial_positions.c.id)
        )
        called = (
            select(trial_cycles)
            .where(
                trial_cycles.c.trial_id == trial_id.value,
                or_(trial_cycles.c.input_tokens.is_not(None), trial_cycles.c.call_without_usage),
            )
            .order_by(trial_cycles.c.planned_at)
        )
        with self._transaction() as connection:
            self._found(connection, trial_id)
            return TrialResults(
                tuple(_equity_of(row) for row in connection.execute(points).mappings()),
                tuple(position_of(row) for row in connection.execute(closed).mappings()),
                tuple(_cost_of(row) for row in connection.execute(called).mappings()),
            )

    def cycles(self, trial_id: TrialId, offset: int, limit: int) -> tuple[TrialCycle, ...]:
        query = (
            select(trial_cycles)
            .where(trial_cycles.c.trial_id == trial_id.value)
            .order_by(trial_cycles.c.planned_at)
            .offset(offset)
            .limit(limit)
        )
        with self._transaction() as connection:
            self._found(connection, trial_id)
            return tuple(_cycle_of(row) for row in connection.execute(query).mappings())

    def _found(self, connection: Connection, trial_id: TrialId, *, locked: bool = False) -> RowMapping:
        query = select(trials).where(trials.c.id == trial_id.value)
        row = connection.execute(query.with_for_update() if locked else query).mappings().first()
        if row is None:
            raise TrialNotFoundError
        return row

    @staticmethod
    def _running(connection: Connection, trial_id: TrialId) -> bool:
        query = select(trials.c.status).where(trials.c.id == trial_id.value).with_for_update()
        return connection.execute(query).scalar_one_or_none() == _name(TrialStatus.RUNNING)

    @staticmethod
    def _change(connection: Connection, trial_id: TrialId, **values: object) -> None:
        connection.execute(update(trials).where(trials.c.id == trial_id.value).values(**values))

    @contextmanager
    def _transaction(self) -> Iterator[Connection]:
        with self._engine.begin() as connection:
            # Local to the transaction: a pooled connection never carries the tenant of a previous request.
            connection.execute(select(func.set_config("app.tenant_id", str(self._tenant_id.value), True)))
            yield connection


def _name(status: TrialStatus) -> str:
    return status.name.lower()


def _row_of(trial: Trial) -> dict[str, object]:
    changes = trial.changes
    return {
        "id": trial.id.value,
        "tenant_id": trial.tenant_id.value,
        "flow_id": trial.subject.flow_id.value,
        "flow_name": trial.subject.flow_name,
        "version": trial.subject.version,
        "changes": _Changes(
            classic_strategy=changes.classic_strategy,
            parameters=dict(changes.parameters),
            preset=changes.preset,
            assets=None if changes.assets is None else list(changes.assets),
            model=changes.model,
            instructions=changes.instructions,
        ),
        "since": trial.period.since,
        "until": trial.period.until,
        "capital": trial.terms.capital,
        "slippage_percent": trial.terms.slippage_percent,
        "cycle_minutes": trial.cycle_minutes,
        "cycles_total": trial.cycles_total,
        "cycles_done": trial.cycles_done,
        "status": _name(trial.status),
        "requested_at": trial.requested_at,
        "started_at": trial.started_at,
        "finished_at": trial.finished_at,
        "error": trial.failure,
        "notes": list(trial.notes),
        "model": trial.model,
        "catalog_cutoff": trial.catalog_cutoff,
    }


def _trial_of(row: RowMapping) -> Trial:
    changes = cast("_Changes", row["changes"])
    assets = changes["assets"]
    return Trial(
        TrialId(row["id"]),
        TenantId(row["tenant_id"]),
        TrialSubject(FlowId(row["flow_id"]), row["flow_name"], row["version"]),
        TrialChanges(
            changes["classic_strategy"],
            frozendict(changes["parameters"]),
            changes["preset"],
            None if assets is None else tuple(assets),
            changes.get("model"),
            changes.get("instructions"),
        ),
        TrialPeriod(row["since"], row["until"]),
        TrialTerms(row["capital"], row["slippage_percent"]),
        row["cycle_minutes"],
        row["cycles_total"],
        row["requested_at"],
        TrialStatus[row["status"].upper()],
        row["cycles_done"],
        row["started_at"],
        row["finished_at"],
        row["error"],
        tuple(row["notes"]),
        row["model"],
        row["catalog_cutoff"],
    )


def _cycle_row(cycle: TrialCycle) -> dict[str, object]:
    return {
        "planned_at": cycle.planned_at,
        "outcome": cycle.outcome.value,
        "decisions": [
            _Decision(
                asset=each.asset,
                action=each.action.value,
                direction=None if each.direction is None else each.direction.value,
                confidence=each.confidence,
                reasoning=each.reasoning,
                motive=each.motive,
                invalidation=each.invalidation,
            )
            for each in cycle.decisions
        ],
        "documents": dict(cycle.documents),
        "error": cycle.failure,
        "input_tokens": None if cycle.cost is None else cycle.cost.input_tokens,
        "output_tokens": None if cycle.cost is None else cycle.cost.output_tokens,
        "cost_usd": None if cycle.cost is None else cycle.cost.cost_usd,
        "call_without_usage": cycle.call_without_usage,
    }


def _cycle_of(row: RowMapping) -> TrialCycle:
    decisions = cast("list[_Decision]", row["decisions"])
    return TrialCycle(
        row["planned_at"],
        CycleOutcome(row["outcome"]),
        tuple(
            RecordedDecision.named(
                each["asset"],
                each["action"],
                each["direction"],
                each["confidence"],
                each["reasoning"],
                motive=each["motive"],
                invalidation=each["invalidation"],
            )
            for each in decisions
        ),
        frozendict(row["documents"]),
        row["error"],
        _call_cost_of(row),
        row["call_without_usage"],
    )


def _cost_of(row: RowMapping) -> CycleCost:
    return CycleCost(row["planned_at"], _call_cost_of(row))


def _call_cost_of(row: RowMapping) -> CallCost | None:
    if row["input_tokens"] is None:
        return None
    return CallCost(row["input_tokens"], row["output_tokens"], row["cost_usd"])


def _equity_row(equity: TrialEquity) -> dict[str, object]:
    snapshot = equity.snapshot
    return {
        "planned_at": snapshot.planned_at,
        "allocated_capital": snapshot.allocated_capital,
        "realized_pnl": snapshot.realized_pnl,
        "unrealized_pnl": snapshot.unrealized_pnl,
        "fees": snapshot.fees,
        "funding": snapshot.funding,
        "btc_value": equity.btc_value,
    }


def _equity_of(row: RowMapping) -> TrialEquity:
    snapshot = EquitySnapshot(
        row["trial_id"],
        row["planned_at"],
        row["allocated_capital"],
        row["realized_pnl"],
        row["unrealized_pnl"],
        row["fees"],
        row["funding"],
    )
    return TrialEquity(snapshot, row["btc_value"])

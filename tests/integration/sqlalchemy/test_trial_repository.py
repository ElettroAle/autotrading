"""The trials have tables of their own, by tenant (ADR le-prove-sono-entita-proprie-del-contesto-flows)."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import Engine, func, select, text, update

from autotrading.adapters.outbound.sqlalchemy.tables import trial_cycles, trial_equity, trial_positions, trials
from autotrading.adapters.outbound.sqlalchemy.tenant_repository import SqlAlchemyTenantRepositoryAdapter
from autotrading.adapters.outbound.sqlalchemy.trial_repository import SqlAlchemyTrialRepositoryAdapter
from autotrading.application.flows.errors import TrialNotCancellableError, TrialNotFoundError
from autotrading.application.tenancy.errors import CrossTenantAccessError
from autotrading.domain.flows.call_cost import CallCost
from autotrading.domain.flows.closed_position import ClosedPosition, CloseReason, PositionEnd
from autotrading.domain.flows.cycle_record import CycleOutcome
from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.flow_cost import CycleCost
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.recorded_decision import RecordedDecision
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.flows.trial import (
    Trial,
    TrialChanges,
    TrialId,
    TrialPeriod,
    TrialStatus,
    TrialSubject,
    TrialTerms,
)
from autotrading.domain.flows.trial_results import TrialCycle, TrialEquity, TrialStep
from autotrading.domain.tenancy.tenant import Tenant
from autotrading.domain.tenancy.tenant_id import TenantId
from autotrading.domain.tenancy.user_id import UserId

pytestmark = pytest.mark.integration

ASKED = datetime(2026, 11, 2, 9, 0, tzinfo=UTC)
SINCE = datetime(2026, 10, 1, tzinfo=UTC)
HOUR = timedelta(hours=1)


def new_tenant(database: Engine) -> TenantId:
    tenant = Tenant.found_for(UserId(f"oid-{uuid4()}"))
    SqlAlchemyTenantRepositoryAdapter(database).add(tenant)
    return tenant.id


def a_trial(tenant_id: TenantId, asked: datetime = ASKED) -> Trial:
    changes = TrialChanges("forza_relativa", frozendict({"forti": "4", "take_profit": None}), None, ("BTC", "ETH"))
    return Trial(
        TrialId.new(),
        tenant_id,
        TrialSubject(FlowId(uuid4()), "alfa", 3),
        changes,
        TrialPeriod(SINCE, SINCE + 48 * HOUR),
        TrialTerms(Decimal("1000.5")),
        60,
        48,
        asked,
    )


def a_step(trial: Trial, hour: int, *, closes: bool = False) -> TrialStep:
    at = SINCE + hour * HOUR
    decision = RecordedDecision.named("BTC", "apri", "long", None, "posto 1 su 2", motive="posto 1 su 2")
    cycle = TrialCycle(at, CycleOutcome.COMPLETED, (decision,), frozendict({"risk_check": {"esiti": []}}))
    snapshot = EquitySnapshot(
        trial.id.value, at, Decimal(1000), Decimal(1), Decimal("2.5"), Decimal("0.3"), Decimal("-0.1")
    )
    position = ClosedPosition(
        trial.tenant_id,
        trial.subject.flow_id,
        "BTC",
        TradeSide.LONG,
        2,
        Decimal(300),
        PositionEnd(Decimal(60060), SINCE, SINCE),
        PositionEnd(Decimal(58941), at),
        Decimal("0.5"),
        CloseReason.STOP_LOSS,
        Decimal("-11.19"),
    )
    return TrialStep(cycle, TrialEquity(snapshot, Decimal("1001.5")), (position,) if closes else (), hour + 1)


def repository(database: Engine, tenant_id: TenantId | None = None) -> SqlAlchemyTrialRepositoryAdapter:
    return SqlAlchemyTrialRepositoryAdapter(database, tenant_id or new_tenant(database))


def running(database: Engine) -> tuple[SqlAlchemyTrialRepositoryAdapter, Trial]:
    tenant_id = new_tenant(database)
    trials_of_tenant, trial = repository(database, tenant_id), a_trial(tenant_id)
    trials_of_tenant.add(trial)
    assert trials_of_tenant.start(trial.id, 48, ASKED)
    return trials_of_tenant, trial


def test_a_trial_is_read_back_as_it_was_asked(database: Engine) -> None:
    tenant_id = new_tenant(database)
    trials_of_tenant, trial = repository(database, tenant_id), a_trial(tenant_id)
    trials_of_tenant.add(trial)
    assert trials_of_tenant.get(trial.id) == trial
    assert trials_of_tenant.list() == (trial,)
    assert trials_of_tenant.next_queued() == trial


def test_the_queue_gives_the_trial_asked_first_and_the_list_the_last_first(database: Engine) -> None:
    tenant_id = new_tenant(database)
    trials_of_tenant = repository(database, tenant_id)
    later, sooner = a_trial(tenant_id, ASKED + HOUR), a_trial(tenant_id)
    trials_of_tenant.add(later)
    trials_of_tenant.add(sooner)
    assert trials_of_tenant.next_queued() == sooner
    assert trials_of_tenant.list() == (later, sooner)


def test_the_steps_of_a_running_trial_are_read_back_as_results_and_cycles(database: Engine) -> None:
    trials_of_tenant, trial = running(database)
    first, second = a_step(trial, 0), a_step(trial, 1, closes=True)
    assert trials_of_tenant.record(trial.id, first)
    assert trials_of_tenant.record(trial.id, second)
    assert trials_of_tenant.record(trial.id, replace(a_step(trial, 2), cycle=None))
    results = trials_of_tenant.results(trial.id)
    assert results.equity[:2] == (first.equity, second.equity)
    assert results.positions == second.closed
    assert trials_of_tenant.cycles(trial.id, 0, 50) == (first.cycle, second.cycle)
    assert trials_of_tenant.cycles(trial.id, 1, 50) == (second.cycle,)
    assert trials_of_tenant.get(trial.id).cycles_done == 3


def test_a_trial_is_started_once_and_ends_with_its_notes_and_reason(database: Engine) -> None:
    trials_of_tenant, trial = running(database)
    assert not trials_of_tenant.start(trial.id, 48, ASKED)
    assert trials_of_tenant.next_queued() is None
    trials_of_tenant.finish(trial.id, TrialStatus.FAILED, ASKED + HOUR, ("nota",), "motivo")
    ended = trials_of_tenant.get(trial.id)
    assert (ended.status, ended.finished_at, ended.notes, ended.failure) == (
        TrialStatus.FAILED,
        ASKED + HOUR,
        ("nota",),
        "motivo",
    )
    with pytest.raises(TrialNotCancellableError):
        trials_of_tenant.cancel(trial.id, ASKED)


def test_a_cancelled_trial_keeps_its_cycles_and_takes_no_more(database: Engine) -> None:
    trials_of_tenant, trial = running(database)
    trials_of_tenant.record(trial.id, a_step(trial, 0))
    cancelled = trials_of_tenant.cancel(trial.id, ASKED + HOUR)
    assert (cancelled.status, cancelled.finished_at) == (TrialStatus.CANCELLED, ASKED + HOUR)
    assert not trials_of_tenant.record(trial.id, a_step(trial, 1))
    trials_of_tenant.finish(trial.id, TrialStatus.COMPLETED, ASKED, ())
    assert trials_of_tenant.get(trial.id).status is TrialStatus.CANCELLED
    assert len(trials_of_tenant.cycles(trial.id, 0, 50)) == 1


def test_a_trial_interrupted_goes_back_in_the_queue_with_nothing_simulated(database: Engine) -> None:
    trials_of_tenant, trial = running(database)
    trials_of_tenant.record(trial.id, a_step(trial, 0, closes=True))
    trials_of_tenant.requeue_running()
    queued = trials_of_tenant.get(trial.id)
    assert (queued.status, queued.cycles_done, queued.started_at) == (TrialStatus.QUEUED, 0, None)
    assert trials_of_tenant.results(trial.id).equity == ()
    assert trials_of_tenant.results(trial.id).positions == ()
    assert trials_of_tenant.cycles(trial.id, 0, 50) == ()


def test_a_deleted_trial_goes_with_everything_it_simulated(database: Engine) -> None:
    trials_of_tenant, trial = running(database)
    trials_of_tenant.record(trial.id, a_step(trial, 0, closes=True))
    trials_of_tenant.delete(trial.id)
    with pytest.raises(TrialNotFoundError):
        trials_of_tenant.get(trial.id)
    assert not trials_of_tenant.record(trial.id, a_step(trial, 1))
    with database.begin() as connection:
        connection.execute(select(func.set_config("app.tenant_id", str(trial.tenant_id.value), True)))
        for table in (trials, trial_cycles, trial_equity, trial_positions):
            assert connection.execute(select(func.count()).select_from(table)).scalar_one() == 0


def test_another_tenant_sees_and_touches_nothing(database: Engine) -> None:
    trials_of_tenant, trial = running(database)
    trials_of_tenant.record(trial.id, a_step(trial, 0))
    other = repository(database)
    assert other.list() == ()
    assert not other.record(trial.id, a_step(trial, 1))
    for attempt in (other.get, other.delete, other.results):
        with pytest.raises(TrialNotFoundError):
            attempt(trial.id)
    with pytest.raises(TrialNotFoundError):
        other.cancel(trial.id, ASKED)
    with pytest.raises(CrossTenantAccessError):
        other.add(trial)
    with database.connect() as connection:
        for name in ("trials", "trial_cycles", "trial_equity", "trial_positions"):
            assert connection.execute(text(f"SELECT count(*) FROM {name}")).scalar_one() == 0  # noqa: S608


def test_the_model_its_cutoff_the_changes_and_the_cost_of_the_calls_are_kept(database: Engine) -> None:
    tenant_id = new_tenant(database)
    adapter = SqlAlchemyTrialRepositoryAdapter(database, tenant_id)
    trial = replace(
        a_trial(tenant_id),
        changes=TrialChanges(model="modello", instructions="prudenza"),
        model="modello",
        catalog_cutoff=date(2026, 7, 1),
    )
    adapter.add(trial)
    assert adapter.get(trial.id) == trial
    adapter.start(trial.id, 48, ASKED)
    first = a_step(trial, 0)
    assert first.cycle is not None
    called = replace(first, cycle=replace(first.cycle, cost=CallCost(1000, 200, Decimal("0.001"))))
    second = a_step(trial, 1)
    assert second.cycle is not None
    unknown = replace(second, cycle=replace(second.cycle, call_without_usage=True))
    for step in (called, unknown, a_step(trial, 2)):
        adapter.record(trial.id, step)

    assert adapter.results(trial.id).costs == (
        CycleCost(SINCE, CallCost(1000, 200, Decimal("0.001"))),
        CycleCost(SINCE + HOUR, None),
    )
    assert adapter.cycles(trial.id, 0, 1) == (called.cycle,)


def test_a_trial_asked_before_the_models_has_none(database: Engine) -> None:
    tenant_id = new_tenant(database)
    adapter = SqlAlchemyTrialRepositoryAdapter(database, tenant_id)
    trial = a_trial(tenant_id)
    adapter.add(trial)
    old: dict[str, object] = {"classic_strategy": "forza_relativa", "parameters": {}, "preset": None, "assets": None}
    with database.begin() as connection:
        connection.execute(select(func.set_config("app.tenant_id", str(tenant_id.value), True)))
        connection.execute(update(trials).where(trials.c.id == trial.id.value).values(changes=old))

    kept = adapter.get(trial.id)

    assert (kept.model, kept.changes.model, kept.changes.instructions) == (None, None, None)

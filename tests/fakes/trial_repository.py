"""Fake of the trials and of what they leave, for every tenant; each adapter shows its own, as row level security
does.
"""

import builtins
from dataclasses import dataclass, field, replace
from datetime import datetime

from autotrading.application.flows.errors import TrialNotCancellableError, TrialNotFoundError
from autotrading.application.tenancy.errors import CrossTenantAccessError
from autotrading.domain.flows.trial import Trial, TrialId, TrialStatus
from autotrading.domain.flows.trial_results import TrialCycle, TrialResults, TrialStep
from autotrading.domain.tenancy.tenant_id import TenantId


@dataclass
class _Kept:
    trial: Trial
    steps: list[TrialStep] = field(default_factory=list)


@dataclass
class TrialStore:
    trials: dict[TrialId, _Kept] = field(default_factory=dict)


class InMemoryTrialRepositoryAdapter:
    def __init__(self, store: TrialStore, tenant_id: TenantId) -> None:
        self._store = store
        self._tenant_id = tenant_id

    def add(self, trial: Trial) -> None:
        if trial.tenant_id != self._tenant_id:
            raise CrossTenantAccessError
        self._store.trials[trial.id] = _Kept(trial)

    def get(self, trial_id: TrialId) -> Trial:
        return self._kept(trial_id).trial

    def list(self) -> tuple[Trial, ...]:
        return tuple(sorted(self._own(), key=lambda trial: trial.requested_at, reverse=True))

    def cancel(self, trial_id: TrialId, at: datetime) -> Trial:
        kept = self._kept(trial_id)
        if not kept.trial.status.open:
            raise TrialNotCancellableError(kept.trial.status.value)
        kept.trial = replace(kept.trial, status=TrialStatus.CANCELLED, finished_at=at)
        return kept.trial

    def delete(self, trial_id: TrialId) -> None:
        self._kept(trial_id)
        del self._store.trials[trial_id]

    def next_queued(self) -> Trial | None:
        queued = [trial for trial in self._own() if trial.status is TrialStatus.QUEUED]
        return min(queued, key=lambda trial: trial.requested_at, default=None)

    def start(self, trial_id: TrialId, cycles_total: int, at: datetime) -> bool:
        kept = self._store.trials.get(trial_id)
        if kept is None or kept.trial.status is not TrialStatus.QUEUED:
            return False
        kept.trial = replace(kept.trial, status=TrialStatus.RUNNING, cycles_total=cycles_total, started_at=at)
        return True

    def record(self, trial_id: TrialId, step: TrialStep) -> bool:
        kept = self._running(trial_id)
        if kept is None:
            return False
        kept.steps.append(step)
        kept.trial = replace(kept.trial, cycles_done=step.cycles_done)
        return True

    def finish(
        self, trial_id: TrialId, status: TrialStatus, at: datetime, notes: tuple[str, ...], failure: str | None = None
    ) -> None:
        kept = self._running(trial_id)
        if kept is not None:
            kept.trial = replace(kept.trial, status=status, finished_at=at, notes=notes, failure=failure)

    def requeue_running(self) -> None:
        for trial in self._own():
            if trial.status is TrialStatus.RUNNING:
                kept = self._store.trials[trial.id]
                kept.steps.clear()
                kept.trial = replace(trial, status=TrialStatus.QUEUED, cycles_done=0, started_at=None)

    def results(self, trial_id: TrialId) -> TrialResults:
        steps = self._kept(trial_id).steps
        called = (step.cycle.model_cost for step in steps if step.cycle is not None)
        return TrialResults(
            tuple(step.equity for step in steps),
            tuple(position for step in steps for position in step.closed),
            tuple(cost for cost in called if cost is not None),
        )

    def cycles(self, trial_id: TrialId, offset: int, limit: int) -> tuple[TrialCycle, ...]:
        steps = self._kept(trial_id).steps
        return tuple(step.cycle for step in steps if step.cycle is not None)[offset : offset + limit]

    def _own(self) -> builtins.list[Trial]:
        return [kept.trial for kept in self._store.trials.values() if kept.trial.tenant_id == self._tenant_id]

    def _kept(self, trial_id: TrialId) -> _Kept:
        kept = self._store.trials.get(trial_id)
        if kept is None or kept.trial.tenant_id != self._tenant_id:
            raise TrialNotFoundError
        return kept

    def _running(self, trial_id: TrialId) -> _Kept | None:
        kept = self._store.trials.get(trial_id)
        return None if kept is None or kept.trial.status is not TrialStatus.RUNNING else kept

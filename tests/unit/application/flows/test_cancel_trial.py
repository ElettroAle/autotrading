"""A trial queued or running is cancelled keeping what it simulated (R4.2.1)."""

from uuid import uuid4

import pytest

from autotrading.application.flows.cancel_trial import CancelTrialUseCase
from autotrading.application.flows.errors import TrialNotCancellableError, TrialNotFoundError
from autotrading.domain.flows.trial import TrialStatus
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.trial_repository import InMemoryTrialRepositoryAdapter, TrialStore
from tests.support.trial_values import ASKED, HOUR, SINCE, a_step, a_trial

LATER = ASKED + HOUR


def test_a_running_trial_is_cancelled_now_and_keeps_its_cycles() -> None:
    tenant = TenantId.new()
    trials = InMemoryTrialRepositoryAdapter(TrialStore(), tenant)
    trial = a_trial(tenant)
    trials.add(trial)
    trials.start(trial.id, 48, ASKED)
    trials.record(trial.id, a_step(SINCE, 1))

    cancelled = CancelTrialUseCase(trials, lambda: LATER).execute(trial.id.value)

    assert (cancelled.status, cancelled.finished_at) == (TrialStatus.CANCELLED, LATER)
    assert len(trials.cycles(trial.id, 0, 50)) == 1


def test_a_trial_already_ended_is_not_cancelled_and_an_unknown_one_is_not_found() -> None:
    tenant = TenantId.new()
    trials = InMemoryTrialRepositoryAdapter(TrialStore(), tenant)
    trial = a_trial(tenant)
    trials.add(trial)
    cancel = CancelTrialUseCase(trials, lambda: LATER)
    cancel.execute(trial.id.value)

    with pytest.raises(TrialNotCancellableError):
        cancel.execute(trial.id.value)
    with pytest.raises(TrialNotFoundError):
        cancel.execute(uuid4())

"""A trial with what it left and its figures, none before its first equity (R4.2.1)."""

from decimal import Decimal
from uuid import uuid4

import pytest

from autotrading.application.flows.errors import TrialNotFoundError
from autotrading.application.flows.read_trial import ReadTrialCommand, ReadTrialUseCase
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.trial_repository import InMemoryTrialRepositoryAdapter, TrialStore
from tests.support.trial_values import ASKED, HOUR, SINCE, a_step, a_trial, no_cutoffs


def test_a_trial_not_yet_run_has_no_results_and_no_figures() -> None:
    tenant = TenantId.new()
    trials = InMemoryTrialRepositoryAdapter(TrialStore(), tenant)
    trial = a_trial(tenant)
    trials.add(trial)

    view = ReadTrialUseCase(trials, no_cutoffs(), lambda: ASKED).execute(ReadTrialCommand(trial.id.value))

    assert (view.trial, view.results.equity, view.statistics) == (trial, (), None)


def test_a_trial_that_ran_gives_its_equity_and_the_figures_on_it() -> None:
    tenant = TenantId.new()
    trials = InMemoryTrialRepositoryAdapter(TrialStore(), tenant)
    trial = a_trial(tenant)
    trials.add(trial)
    trials.start(trial.id, 48, ASKED)
    trials.record(trial.id, a_step(SINCE, 1, realized="50"))

    view = ReadTrialUseCase(trials, no_cutoffs(), lambda: ASKED).execute(ReadTrialCommand(trial.id.value))

    assert [point.snapshot.equity for point in view.results.equity] == [Decimal(550)]
    assert view.statistics is not None
    assert view.statistics.return_percent == Decimal("10.00")


def test_an_unknown_trial_is_not_found() -> None:
    trials = InMemoryTrialRepositoryAdapter(TrialStore(), TenantId.new())

    with pytest.raises(TrialNotFoundError):
        ReadTrialUseCase(trials, no_cutoffs(), lambda: ASKED).execute(ReadTrialCommand(uuid4()))


def test_a_period_cuts_the_curve_shown_and_not_the_figures() -> None:
    tenant = TenantId.new()
    trials = InMemoryTrialRepositoryAdapter(TrialStore(), tenant)
    trial = a_trial(tenant)
    trials.add(trial)
    trials.start(trial.id, 48, ASKED)
    trials.record(trial.id, a_step(SINCE, 1, realized="50"))
    later = ReadTrialCommand(trial.id.value, "range", SINCE + HOUR, SINCE + 2 * HOUR)

    view = ReadTrialUseCase(trials, no_cutoffs(), lambda: ASKED).execute(later)

    assert view.results.equity == ()
    assert view.statistics is not None

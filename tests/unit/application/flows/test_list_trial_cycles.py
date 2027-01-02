"""The cycles of a trial, 50 a page from the oldest (R4.2.1)."""

from uuid import uuid4

import pytest

from autotrading.application.flows.errors import TrialNotFoundError
from autotrading.application.flows.list_trial_cycles import ListTrialCyclesCommand, ListTrialCyclesUseCase
from autotrading.domain.flows.errors import InvalidPageNumberError
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.trial_repository import InMemoryTrialRepositoryAdapter, TrialStore
from tests.support.trial_values import ASKED, HOUR, SINCE, a_step, a_trial


def a_trial_of_cycles(count: int) -> tuple[ListTrialCyclesUseCase, ListTrialCyclesCommand]:
    tenant = TenantId.new()
    trials = InMemoryTrialRepositoryAdapter(TrialStore(), tenant)
    trial = a_trial(tenant)
    trials.add(trial)
    trials.start(trial.id, count, ASKED)
    for index in range(count):
        trials.record(trial.id, a_step(SINCE + index * HOUR, index + 1))
    return ListTrialCyclesUseCase(trials), ListTrialCyclesCommand(trial.id.value)


def test_a_page_holds_50_cycles_and_the_next_one_the_rest() -> None:
    use_case, first = a_trial_of_cycles(51)

    first_page = use_case.execute(first)
    second_page = use_case.execute(ListTrialCyclesCommand(first.trial_id, 2))

    assert (len(first_page), first_page[0].planned_at) == (50, SINCE)
    assert [cycle.planned_at for cycle in second_page] == [SINCE + 50 * HOUR]
    assert use_case.execute(ListTrialCyclesCommand(first.trial_id, 3)) == ()


def test_a_page_below_one_is_refused_and_an_unknown_trial_is_not_found() -> None:
    use_case, first = a_trial_of_cycles(1)

    with pytest.raises(InvalidPageNumberError):
        use_case.execute(ListTrialCyclesCommand(first.trial_id, 0))
    with pytest.raises(TrialNotFoundError):
        use_case.execute(ListTrialCyclesCommand(uuid4()))

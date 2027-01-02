from dataclasses import dataclass
from uuid import UUID

from autotrading.application.flows.ports import TrialRepositoryPort
from autotrading.domain.flows.page_number import PageNumber
from autotrading.domain.flows.trial import TrialId
from autotrading.domain.flows.trial_results import TrialCycle

CYCLES_PER_PAGE = 50


@dataclass(frozen=True, slots=True)
class ListTrialCyclesCommand:
    trial_id: UUID
    page: int = 1


class ListTrialCyclesUseCase:
    """The cycles of a trial with their decisions and the reasons of the strategy, 50 a page, oldest first (R4.2.1)."""

    def __init__(self, trials: TrialRepositoryPort) -> None:
        self._trials = trials

    def execute(self, command: ListTrialCyclesCommand) -> tuple[TrialCycle, ...]:
        page = PageNumber(command.page)
        return self._trials.cycles(TrialId(command.trial_id), page.offset(CYCLES_PER_PAGE), CYCLES_PER_PAGE)

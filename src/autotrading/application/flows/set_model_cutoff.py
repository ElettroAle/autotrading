from dataclasses import dataclass
from datetime import date

from autotrading.application.flows.errors import InvalidFlowSettingError
from autotrading.application.flows.ports import ModelCutoffRepositoryPort, ModelDescriptionsPort
from autotrading.domain.agent.errors import ModelNotAvailableError
from autotrading.domain.flows.flow_setting import FlowSetting


@dataclass(frozen=True, slots=True)
class SetModelCutoffCommand:
    """The cutoff the user declares for a model; none withdraws the one declared."""

    model: str
    cutoff: date | None


class SetModelCutoffUseCase:
    """Keeps the training cutoff the user declares for a model of the catalog, which holds for the flows and trials of
    the user where the catalog declares none (R4.2.5, ADR cutoff-dei-modelli-per-le-prove).
    """

    def __init__(self, cutoffs: ModelCutoffRepositoryPort, models: ModelDescriptionsPort) -> None:
        self._cutoffs = cutoffs
        self._models = models

    def execute(self, command: SetModelCutoffCommand) -> None:
        if command.cutoff is None:
            self._cutoffs.withdraw(command.model)
            return
        try:
            name = self._models.execute(command.model).name
        except ModelNotAvailableError as error:
            raise InvalidFlowSettingError(str(error), FlowSetting.MODEL) from error
        self._cutoffs.declare(name, command.cutoff)

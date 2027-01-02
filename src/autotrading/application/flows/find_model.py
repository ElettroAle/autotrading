from collections.abc import Mapping

from autotrading.application.flows.errors import FlowModelCatalogUnavailableError
from autotrading.application.flows.ports import FlowModelsPort
from autotrading.domain.agent.errors import ModelNotAvailableError
from autotrading.domain.agent.model_definition import ModelDefinition


class FindModelUseCase:
    """A model as the gateway that offers it describes it; an unavailable catalog does not hide the others."""

    def __init__(self, models: Mapping[str, FlowModelsPort]) -> None:
        self._models = models

    def execute(self, model: str) -> ModelDefinition:
        unavailable: FlowModelCatalogUnavailableError | None = None
        for models in self._models.values():
            try:
                return models.definition_of(model)
            except ModelNotAvailableError:
                continue
            except FlowModelCatalogUnavailableError as error:
                unavailable = error
        if unavailable is not None:
            raise unavailable
        raise ModelNotAvailableError(model)

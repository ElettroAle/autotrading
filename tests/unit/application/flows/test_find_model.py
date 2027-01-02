"""A model as the gateway that offers it describes it (R1.4.2)."""

import pytest

from autotrading.application.flows.errors import FlowModelCatalogUnavailableError
from autotrading.application.flows.find_model import FindModelUseCase
from autotrading.domain.agent.errors import ModelNotAvailableError
from autotrading.domain.agent.model_catalog import ModelCatalog
from autotrading.domain.agent.model_definition import ModelDefinition
from tests.fakes.model_catalog import InMemoryModelCatalogAdapter
from tests.support.flows import TEMPERATURE

OFFERED = ModelDefinition("openrouter/deepseek-chat", (TEMPERATURE,))
DOWN = InMemoryModelCatalogAdapter(ModelCatalog(()), available=False)
UP = InMemoryModelCatalogAdapter(ModelCatalog((OFFERED,)))


def test_an_unavailable_catalog_does_not_hide_the_models_of_the_others() -> None:
    assert FindModelUseCase({"down": DOWN, "up": UP}).execute(OFFERED.name) == OFFERED


def test_a_model_no_catalog_offers_is_not_available() -> None:
    with pytest.raises(ModelNotAvailableError):
        FindModelUseCase({"up": UP}).execute("openrouter/other")


def test_a_model_not_found_while_a_catalog_is_down_says_the_catalog_is_unavailable() -> None:
    with pytest.raises(FlowModelCatalogUnavailableError):
        FindModelUseCase({"down": DOWN, "up": UP}).execute("openrouter/other")

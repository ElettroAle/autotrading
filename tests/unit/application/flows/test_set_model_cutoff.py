"""The cutoff the user declares for a model of the catalog, and the model found in the catalogs (R4.2.5)."""

from datetime import date

import pytest

from autotrading.application.flows.errors import FlowModelCatalogUnavailableError, InvalidFlowSettingError
from autotrading.application.flows.find_model import FindModelUseCase
from autotrading.application.flows.set_model_cutoff import SetModelCutoffCommand, SetModelCutoffUseCase
from autotrading.domain.agent.errors import ModelNotAvailableError
from autotrading.domain.agent.model_definition import ModelDefinition
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.model_catalog import InMemoryModelCatalogAdapter
from tests.fakes.model_cutoff_repository import InMemoryModelCutoffRepositoryAdapter
from tests.support.flows import OPENROUTER_MODEL, scenario_catalog

DAY = date(2026, 3, 1)


def a_catalog(*, available: bool = True) -> InMemoryModelCatalogAdapter:
    return InMemoryModelCatalogAdapter(scenario_catalog(), available=available)


def test_a_model_is_found_in_the_catalog_that_offers_it_even_with_another_one_unavailable() -> None:
    find = FindModelUseCase({"spento": a_catalog(available=False), "acceso": a_catalog()})

    assert find.execute(OPENROUTER_MODEL).name == OPENROUTER_MODEL


def test_a_model_nobody_offers_is_not_available_and_unknown_with_a_catalog_down() -> None:
    with pytest.raises(ModelNotAvailableError):
        FindModelUseCase({"acceso": a_catalog()}).execute("nessuno")
    with pytest.raises(FlowModelCatalogUnavailableError):
        FindModelUseCase({"spento": a_catalog(available=False)}).execute("nessuno")


def test_the_cutoff_of_a_model_of_the_catalog_is_declared_and_withdrawn() -> None:
    cutoffs = InMemoryModelCutoffRepositoryAdapter({}, TenantId.new())
    use_case = SetModelCutoffUseCase(cutoffs, FindModelUseCase({"models": a_catalog()}))

    use_case.execute(SetModelCutoffCommand(OPENROUTER_MODEL, DAY))
    assert cutoffs.declared() == {OPENROUTER_MODEL: DAY}

    use_case.execute(SetModelCutoffCommand(OPENROUTER_MODEL, None))
    assert cutoffs.declared() == {}


def test_a_model_outside_the_catalogs_takes_no_cutoff() -> None:
    cutoffs = InMemoryModelCutoffRepositoryAdapter({}, TenantId.new())
    use_case = SetModelCutoffUseCase(cutoffs, FindModelUseCase({"models": a_catalog()}))

    with pytest.raises(InvalidFlowSettingError):
        use_case.execute(SetModelCutoffCommand("nessuno", DAY))

    assert cutoffs.declared() == {}


class _AliasedModels:
    """A catalog that knows a model by another name than the one asked."""

    def execute(self, model: str) -> ModelDefinition:
        return a_catalog().definition_of(model.removesuffix(":latest"))


def test_the_cutoff_kept_is_answered_with_the_name_of_the_catalog() -> None:
    cutoffs = InMemoryModelCutoffRepositoryAdapter({}, TenantId.new())
    use_case = SetModelCutoffUseCase(cutoffs, _AliasedModels())

    declared = use_case.execute(SetModelCutoffCommand(f"{OPENROUTER_MODEL}:latest", DAY))
    withdrawn = use_case.execute(SetModelCutoffCommand(OPENROUTER_MODEL, None))

    assert (declared.model, declared.cutoff) == (OPENROUTER_MODEL, DAY)
    assert (withdrawn.model, withdrawn.cutoff) == (OPENROUTER_MODEL, None)

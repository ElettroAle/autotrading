"""The configuration a trial runs, classic or with the agent (R4.2.1)."""

from dataclasses import replace
from decimal import Decimal

import pytest

from autotrading.application.flows.configure_trial import ConfigureTrialCommand, ConfigureTrialUseCase
from autotrading.application.flows.errors import InvalidFlowSettingError
from autotrading.domain.flows.flow_configuration import FlowConfiguration
from autotrading.domain.flows.selections import ModelSelection
from autotrading.domain.flows.strategy_kind import StrategyKind
from autotrading.domain.flows.trial import TrialChanges
from tests.fakes.model_settings import FakeModelSettingsAdapter
from tests.fakes.strategy_sources import FakeStrategySourcesAdapter
from tests.support.flows import OPENROUTER_MODEL, a_configuration
from tests.support.trial_values import a_classic_configuration

CAPITAL = Decimal(900)


def discretionary() -> FlowConfiguration:
    model = ModelSelection(OPENROUTER_MODEL, {"temperature": Decimal("0.5")})
    return replace(a_configuration(), strategy_kind=StrategyKind.DISCRETIONARY, model=model)


def configured(saved: FlowConfiguration, changes: TrialChanges, models: FakeModelSettingsAdapter) -> FlowConfiguration:
    use_case = ConfigureTrialUseCase(FakeStrategySourcesAdapter(), models)
    return use_case.execute(ConfigureTrialCommand(saved, changes, CAPITAL))


def test_a_classic_trial_takes_the_sources_of_its_strategy_and_asks_no_model() -> None:
    models = FakeModelSettingsAdapter()

    configuration = configured(a_classic_configuration(), TrialChanges(), models)

    assert (configuration.model, configuration.allocated_capital, models.asked) == (None, CAPITAL, [])


def test_the_saved_model_keeps_its_parameters() -> None:
    models = FakeModelSettingsAdapter(OPENROUTER_MODEL)

    configuration = configured(discretionary(), TrialChanges(model=OPENROUTER_MODEL), models)

    assert dict(configuration.assigned_model.parameters) == {"temperature": "0.5"}
    assert models.asked == [OPENROUTER_MODEL]


def test_another_model_takes_its_own_defaults() -> None:
    models = FakeModelSettingsAdapter("altro")

    configuration = configured(discretionary(), TrialChanges(model="altro"), models)

    assert (configuration.assigned_model.name, dict(configuration.assigned_model.parameters)) == (
        "altro",
        {"temperature": Decimal(1)},
    )


def test_a_model_the_user_cannot_use_is_refused() -> None:
    with pytest.raises(InvalidFlowSettingError):
        configured(discretionary(), TrialChanges(), FakeModelSettingsAdapter())

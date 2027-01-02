from dataclasses import dataclass
from decimal import Decimal

from autotrading.application.flows.create_flow import model_of
from autotrading.application.flows.ports import ModelSettingsPort, StrategySourcesPort
from autotrading.domain.flows.flow_configuration import FlowConfiguration
from autotrading.domain.flows.selections import ModelSelection
from autotrading.domain.flows.trial import TrialChanges


@dataclass(frozen=True, slots=True)
class ConfigureTrialCommand:
    """The saved version of the flow, the changes only for the trial and its virtual capital."""

    saved: FlowConfiguration
    changes: TrialChanges
    capital: Decimal


class ConfigureTrialUseCase:
    """The configuration a trial runs, the same when it is planned and when the worker runs it (R4.2.1): a classic
    strategy with the sources it activates, or the agent with a model whose provider key the user registered.
    """

    def __init__(self, strategy_sources: StrategySourcesPort, models: ModelSettingsPort) -> None:
        self._strategy_sources = strategy_sources
        self._models = models

    def execute(self, command: ConfigureTrialCommand) -> FlowConfiguration:
        saved, changes = command.saved, command.changes
        if changes.classic(saved):
            sources = self._strategy_sources.execute(changes.setup(saved).sources)
            return changes.classic_configuration(saved, sources, command.capital)
        return changes.discretionary_configuration(saved, self._model(saved, changes), command.capital)

    def _model(self, saved: FlowConfiguration, changes: TrialChanges) -> ModelSelection:
        """The saved model keeps its parameters; another one takes its own defaults."""
        current = saved.model
        if current is not None and changes.model in {None, current.name}:
            return model_of(self._models, current.name, current.parameters)
        return model_of(self._models, changes.model, {})

from datetime import datetime

from autotrading.application.flows.ports import TrialExchangePort
from autotrading.application.flows.trial_world import TrialWorld
from autotrading.domain.flows.asset_universe import UniverseRefresh, UniverseUpdate, universe_due
from autotrading.domain.flows.trial_history import TrialHistory
from autotrading.domain.flows.trial_universe import universe_at


class RefreshTrialUniverseUseCase:
    """The automatic universe of a trial, chosen at its first cycle and in the first from each Monday with the volumes
    known then; the positions on the assets that leave are closed (R7.2.4, R4.2.2).
    """

    def __init__(self, world: TrialWorld, exchange: TrialExchangePort, history: TrialHistory) -> None:
        self._world = world
        self._exchange = exchange
        self._history = history

    def execute(self, at: datetime) -> None:
        configuration = self._world.current.flow.configuration
        universe = configuration.asset_universe
        latest = self._world.refresh
        updated_at = None if latest is None or latest.update is None else latest.update.updated_at
        if universe is None or not universe_due(updated_at, at):
            return
        chosen = universe_at(universe, self._history, at)
        previous = () if updated_at is None else configuration.assets
        update = UniverseUpdate.following(previous, chosen, at)
        self._exchange.close_exits(update.exited)
        self._world.choose(UniverseRefresh(update), chosen)

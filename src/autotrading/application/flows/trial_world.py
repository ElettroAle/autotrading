"""What changes as a trial goes: its synthetic flow, whose assets the automatic universe replaces (R7.2.4)."""

from dataclasses import dataclass, replace
from datetime import datetime

from autotrading.domain.flows.asset_universe import UniverseRefresh
from autotrading.domain.flows.flow import Flow


@dataclass(frozen=True, slots=True)
class TrialFlow:
    """The synthetic flow of a trial, which holds no account of the tenant."""

    flow: Flow
    currency: str
    since: datetime


class TrialWorld:
    """The configuration in force as the trial goes, and what the universe did at its latest update."""

    def __init__(self, trial_flow: TrialFlow) -> None:
        self.current = trial_flow
        self.refresh: UniverseRefresh | None = None

    def choose(self, refresh: UniverseRefresh, assets: tuple[str, ...]) -> None:
        flow = self.current.flow
        configuration = replace(flow.configuration, assets=assets)
        self.current = replace(self.current, flow=replace(flow, configuration=configuration))
        self.refresh = refresh

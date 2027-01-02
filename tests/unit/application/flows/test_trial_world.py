"""The synthetic flow of a trial, whose assets the universe replaces as it goes (R7.2.4)."""

from autotrading.application.flows.trial_world import TrialFlow, TrialWorld
from autotrading.domain.flows.asset_universe import UniverseRefresh, UniverseUpdate
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.support.trial_values import SINCE, a_classic_flow


def test_before_any_choice_the_world_is_the_flow_of_the_trial() -> None:
    trial_flow = TrialFlow(a_classic_flow(TenantId.new()), "USDC", SINCE)

    world = TrialWorld(trial_flow)

    assert (world.current, world.refresh) == (trial_flow, None)


def test_a_choice_replaces_the_assets_and_keeps_everything_else() -> None:
    trial_flow = TrialFlow(a_classic_flow(TenantId.new()), "USDC", SINCE)
    world = TrialWorld(trial_flow)
    refresh = UniverseRefresh(UniverseUpdate.following(("BTC", "ETH"), ("SOL",), SINCE))

    world.choose(refresh, ("SOL",))

    assert (world.current.flow.configuration.assets, world.refresh) == (("SOL",), refresh)
    assert (world.current.flow.id, world.current.currency, world.current.since) == (trial_flow.flow.id, "USDC", SINCE)
    assert trial_flow.flow.configuration.assets == ("BTC", "ETH")

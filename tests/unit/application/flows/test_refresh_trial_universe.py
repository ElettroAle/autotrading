"""The automatic universe of a trial: at its first cycle, then in the first from each Monday (R7.2.4, R4.2.2)."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

from autotrading.application.flows.refresh_trial_universe import RefreshTrialUniverseUseCase
from autotrading.application.flows.trial_world import TrialFlow, TrialWorld
from autotrading.domain.flows.asset_universe import AssetUniverse
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.trial_exchange import FakeTrialExchangeAdapter
from tests.support.trial_values import HOUR, SINCE, a_classic_configuration, a_classic_flow
from tests.support.universe_histories import a_daily_history

# The first of October 2026 is a Thursday: ETH takes the lead before the Monday that follows.
MONDAY = datetime(2026, 10, 5, tzinfo=UTC)
ONE_ASSET = AssetUniverse(size=1, volume_days=7, minimum_age_days=0)


def a_refresh(universe: AssetUniverse | None) -> tuple[RefreshTrialUniverseUseCase, TrialWorld, list[tuple[str, ...]]]:
    assets = () if universe else ("BTC",)
    configuration = replace(a_classic_configuration(assets=assets), asset_universe=universe)
    world = TrialWorld(TrialFlow(a_classic_flow(TenantId.new(), configuration), "USDC", SINCE))
    exchange = FakeTrialExchangeAdapter(SINCE)
    history = a_daily_history(raised_from=SINCE + timedelta(days=1))
    return RefreshTrialUniverseUseCase(world, exchange, history), world, exchange.exits


def test_a_list_of_assets_is_never_chosen_again() -> None:
    use_case, world, exits = a_refresh(None)

    use_case.execute(SINCE)

    assert (world.refresh, world.current.flow.configuration.assets, exits) == (None, ("BTC",), [])


def test_the_first_cycle_chooses_and_nothing_leaves() -> None:
    use_case, world, exits = a_refresh(ONE_ASSET)

    use_case.execute(SINCE)

    assert world.current.flow.configuration.assets == ("BTC",)
    assert world.refresh is not None
    assert world.refresh.update is not None
    assert (world.refresh.update.updated_at, world.refresh.update.entered) == (SINCE, ("BTC",))
    assert exits == [()]


def test_the_universe_waits_for_monday_then_closes_what_left() -> None:
    use_case, world, exits = a_refresh(ONE_ASSET)
    use_case.execute(SINCE)

    use_case.execute(MONDAY - HOUR)
    assert (world.current.flow.configuration.assets, exits) == (("BTC",), [()])

    use_case.execute(MONDAY)
    assert (world.current.flow.configuration.assets, exits) == (("ETH",), [(), ("BTC",)])

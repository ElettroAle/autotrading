"""A cycle of a trial starts from the universe of its instant, then reads its flow (R7.2.4)."""

from dataclasses import replace

from autotrading.application.flows.read_cycle_flow import ReadCycleFlowCommand
from autotrading.application.flows.refresh_trial_universe import RefreshTrialUniverseUseCase
from autotrading.application.flows.start_trial_cycle import StartTrialCycleUseCase
from autotrading.application.flows.trial_world import TrialFlow, TrialWorld
from autotrading.domain.flows.asset_universe import AssetUniverse
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.cycle_flow_reader import FakeCycleFlowReaderAdapter
from tests.fakes.trial_exchange import FakeTrialExchangeAdapter
from tests.support.trial_cycle_flows import a_cycle_flow
from tests.support.trial_values import HOUR, SINCE, a_classic_configuration, a_classic_flow
from tests.support.universe_histories import a_daily_history


def test_the_universe_of_the_planned_instant_is_chosen_before_the_flow_is_read() -> None:
    universe = AssetUniverse(size=1, volume_days=7, minimum_age_days=0)
    configuration = replace(a_classic_configuration(assets=()), asset_universe=universe)
    world = TrialWorld(TrialFlow(a_classic_flow(TenantId.new(), configuration), "USDC", SINCE))
    refresh = RefreshTrialUniverseUseCase(world, FakeTrialExchangeAdapter(SINCE), a_daily_history())
    flow = a_cycle_flow()
    reader = FakeCycleFlowReaderAdapter(flow)

    snapshot = StartTrialCycleUseCase(refresh, reader).execute(flow.flow.id.value, SINCE, SINCE + HOUR)

    assert world.refresh is not None
    assert world.refresh.update is not None
    assert world.refresh.update.updated_at == SINCE + HOUR
    assert reader.asked == [ReadCycleFlowCommand(flow.flow.id, SINCE, reconciled=False)]
    assert (snapshot.state, snapshot.sources) == (flow, flow.sources)
    assert [source.source for source in snapshot.sources] == ["indicatori"]

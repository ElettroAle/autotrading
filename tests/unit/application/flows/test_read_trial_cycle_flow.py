"""The flow of a cycle of a trial, read on its virtual account (R4.2.3, R5.5.2)."""

from dataclasses import replace
from decimal import Decimal

from autotrading.application.flows.ports import TrialAccount
from autotrading.application.flows.read_cycle_flow import ReadCycleFlowCommand
from autotrading.application.flows.read_trial_cycle_flow import TRIAL_EXCHANGE, ReadTrialCycleFlowUseCase
from autotrading.application.flows.trial_world import TrialFlow, TrialWorld
from autotrading.domain.flows.account_activity import AccountPosition
from autotrading.domain.flows.asset_universe import UniverseRefresh, UniverseUpdate
from autotrading.domain.flows.consecutive_loss_limit import ConsecutiveLossLimit
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.trial_exchange import FakeTrialExchangeAdapter
from tests.support.closings import a_closing
from tests.support.trial_values import HOUR, SINCE, a_classic_configuration, a_classic_flow

TENANT = TenantId.new()
NOW = SINCE + 5 * HOUR
HELD = AccountPosition(
    "BTC", TradeSide.LONG, Decimal("0.01"), Decimal(30), Decimal(12), 2, Decimal(60000), Decimal(61200)
)
ACCOUNT = TrialAccount(Decimal(510), Decimal(480), (HELD,), Decimal(5), Decimal(2), Decimal(-1), frozendict({}))


def read(flow: Flow, exchange: FakeTrialExchangeAdapter) -> tuple[ReadTrialCycleFlowUseCase, TrialWorld]:
    world = TrialWorld(TrialFlow(flow, "USDC", SINCE))
    return ReadTrialCycleFlowUseCase(world, exchange), world


def test_the_flow_of_the_cycle_is_the_one_of_the_trial_on_its_virtual_account() -> None:
    flow = a_classic_flow(TENANT)
    use_case, _ = read(flow, FakeTrialExchangeAdapter(NOW, ACCOUNT))

    cycle = use_case.execute(ReadCycleFlowCommand(flow.id, SINCE, reconciled=False))

    assert (cycle.tenant_id, cycle.flow, cycle.started_at) == (TENANT, flow, SINCE)
    assert (cycle.account_name, cycle.exchange) == (TRIAL_EXCHANGE, TRIAL_EXCHANGE)
    assert (cycle.account.currency, cycle.account.balance, cycle.account.available_margin) == (
        "USDC",
        Decimal(510),
        Decimal(480),
    )
    [position] = cycle.account.positions
    assert (position.asset, position.size, position.unrealized_pnl, position.liquidation_price) == (
        "BTC",
        Decimal("0.01"),
        Decimal(12),
        None,
    )
    state = cycle.attributed
    assert (state.allocated_capital, state.realized_pnl, state.fees, state.funding) == (
        Decimal(500),
        Decimal(5),
        Decimal(2),
        Decimal(-1),
    )
    assert (state.reopening_blocks, cycle.universe) == ((), None)


def test_the_latest_choice_of_the_universe_is_the_flow_the_cycle_reads() -> None:
    flow = a_classic_flow(TENANT)
    use_case, world = read(flow, FakeTrialExchangeAdapter(NOW))
    refresh = UniverseRefresh(UniverseUpdate.following((), ("ETH",), NOW))
    world.choose(refresh, ("ETH",))

    cycle = use_case.execute(ReadCycleFlowCommand(flow.id, SINCE, reconciled=False))

    assert (cycle.configuration.assets, cycle.universe) == (("ETH",), refresh)


def test_consecutive_losses_of_the_trial_block_the_reopenings() -> None:
    configuration = replace(a_classic_configuration(), consecutive_loss_limit=ConsecutiveLossLimit(1, 24, 120))
    flow = a_classic_flow(TENANT, configuration)
    loss = a_closing(TradeSide.SHORT, "ETH", NOW - HOUR, Decimal(-3), tenant_id=TENANT, flow_id=flow.id)
    use_case, _ = read(flow, FakeTrialExchangeAdapter(NOW, closings=(loss,)))

    cycle = use_case.execute(ReadCycleFlowCommand(flow.id, SINCE, reconciled=False))

    [block] = cycle.attributed.reopening_blocks
    assert (block.side, block.asset, block.until) == (TradeSide.SHORT, "ETH", NOW + HOUR)

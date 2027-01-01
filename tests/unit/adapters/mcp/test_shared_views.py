"""The shared assets as the MCP server answers them (ADR quote-leggibili-da-dashboard-api-e-mcp)."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from autotrading.adapters.inbound.mcp.account_state_views import AccountQuotaView, AccountStateView, SharedPositionView
from autotrading.adapters.inbound.mcp.reading_views import PositionView
from autotrading.domain.accounts.account_state import AccountState
from autotrading.domain.accounts.balance import Balance
from autotrading.domain.accounts.position import PositionSide
from autotrading.domain.accounts.shared_position import AccountQuota, SharedPosition
from autotrading.domain.flows.account_activity import AccountPosition
from autotrading.domain.flows.asset_quota import QuotaBook
from autotrading.domain.flows.flow_id import FlowId
from autotrading.domain.flows.flow_state import FlowState
from autotrading.domain.flows.trade_side import TradeSide

FLOW = uuid4()
QUOTA = AccountQuota(FLOW, "alfa", PositionSide.SHORT, Decimal("0.5"), Decimal(100), 3)


def test_a_quota_answers_the_side_size_entry_and_leverage_of_its_flow() -> None:
    assert AccountQuotaView.of(QUOTA) == AccountQuotaView(str(FLOW), "alfa", "short", "0.5", "100", 3)


def test_a_shared_position_has_the_side_of_its_net_size() -> None:
    view = SharedPositionView.of(SharedPosition.of("SOL", Decimal("-0.5"), (QUOTA,)))

    assert view == SharedPositionView("SOL", "short", "0.5", [AccountQuotaView.of(QUOTA)])


def test_quotas_that_cancel_each_other_out_have_no_side() -> None:
    view = SharedPositionView.of(SharedPosition.of("SOL", Decimal(0), (QUOTA,)))

    assert (view.side, view.size) == (None, "0")


def test_the_state_of_an_account_lists_its_shared_assets() -> None:
    usdc = Balance(Decimal(1000), "USDC")
    shared = SharedPosition.of("SOL", Decimal("-0.5"), (QUOTA,))
    state = AccountState(usdc, usdc, (), datetime(2026, 12, 30, tzinfo=UTC), (shared,))

    assert AccountStateView.of(state).shared_assets == [SharedPositionView.of(shared)]


def test_a_position_of_a_flow_says_whether_its_asset_is_shared() -> None:
    def position(asset: str) -> AccountPosition:
        return AccountPosition(
            asset, TradeSide.LONG, Decimal(1), Decimal(20), Decimal(3), 1, Decimal(100), Decimal(103)
        )

    held = (position("SOL"), position("BTC"))
    book = QuotaBook(shared=frozenset({"SOL"}))
    state = FlowState(FlowId.new(), "USDC", Decimal(300), held, Decimal(0), Decimal(0), Decimal(0), quotas=book)

    assert [PositionView.of(each, state).shared for each in held] == [True, False]

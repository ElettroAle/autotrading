"""The shared assets of an account as the API and the MCP server answer them (ADR
quote-leggibili-da-dashboard-api-e-mcp)."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from autotrading.adapters.inbound.api.account_state import AccountStateResponse
from autotrading.adapters.inbound.mcp.account_state_views import AccountStateView
from autotrading.domain.accounts.account_state import AccountState
from autotrading.domain.accounts.balance import Balance
from autotrading.domain.accounts.position import PositionSide
from autotrading.domain.accounts.shared_position import AccountQuota, SharedPosition

FLOW = uuid4()


def state_sharing(size: str) -> AccountState:
    usdc = Balance(Decimal(1000), "USDC")
    quota = AccountQuota(FLOW, "alfa", PositionSide.SHORT, Decimal("0.5"), Decimal(100), 3)
    shared = SharedPosition.of("SOL", Decimal(size), (quota,))
    return AccountState(usdc, usdc, (), datetime(2026, 12, 30, tzinfo=UTC), (shared,))


def test_a_shared_asset_answers_its_net_position_and_quotas() -> None:
    (shared,) = AccountStateResponse.of(state_sharing("-0.5")).shared_assets

    assert shared.model_dump() == {
        "asset": "SOL",
        "side": "short",
        "size": "0.5",
        "quotas": [
            {"flow_id": FLOW, "flow_name": "alfa", "side": "short", "size": "0.5", "entry_price": "100", "leverage": 3}
        ],
    }


def test_quotas_that_cancel_each_other_out_have_no_side() -> None:
    (answered,) = AccountStateResponse.of(state_sharing("0")).shared_assets
    (shown,) = AccountStateView.of(state_sharing("0")).shared_assets

    assert (answered.side, answered.size, shown.side, shown.size) == (None, "0", None, "0")

"""What the reading of the state of an account gives back: the same fields and texts the API gives the dashboard."""

from dataclasses import dataclass

from autotrading.adapters.inbound.mcp.formats import instant_text, optional_text
from autotrading.domain.accounts.account_state import AccountState
from autotrading.domain.accounts.balance import Balance
from autotrading.domain.accounts.position import Position
from autotrading.domain.accounts.shared_position import AccountQuota, SharedPosition


@dataclass(frozen=True)
class AmountView:
    """An amount with its currency, as text so that no precision is lost on the way (ADR 0018)."""

    amount: str
    currency: str

    @classmethod
    def of(cls, balance: Balance) -> AmountView:
        return cls(amount=str(balance.amount), currency=balance.currency)


@dataclass(frozen=True)
class AccountPositionView:
    """An open position of the account as the exchange reports it; no liquidation price when the margin covers any
    move of the price (R0.2.2)."""

    coin: str
    side: str
    size: str
    leverage: int
    entry_price: str
    mark_price: str
    unrealized_pnl: str
    liquidation_price: str | None

    @classmethod
    def of(cls, position: Position) -> AccountPositionView:
        return cls(
            coin=position.coin,
            side=position.side.value,
            size=str(position.size),
            leverage=position.leverage,
            entry_price=str(position.entry_price),
            mark_price=str(position.mark_price),
            unrealized_pnl=str(position.unrealized_pnl),
            liquidation_price=optional_text(position.liquidation_price),
        )


@dataclass(frozen=True)
class AccountQuotaView:
    """The quota of a flow on a shared asset: its own side, quantity, entry price and leverage (R1.1.10)."""

    flow_id: str
    flow_name: str
    side: str
    size: str
    entry_price: str
    leverage: int

    @classmethod
    def of(cls, quota: AccountQuota) -> AccountQuotaView:
        return cls(
            flow_id=str(quota.flow_id),
            flow_name=quota.flow_name,
            side=quota.side.value,
            size=str(quota.size),
            entry_price=str(quota.entry_price),
            leverage=quota.leverage,
        )


@dataclass(frozen=True)
class SharedPositionView:
    """The net position of a shared asset, without a side when the quotas cancel each other out, and its quotas."""

    asset: str
    side: str | None
    size: str
    quotas: list[AccountQuotaView]

    @classmethod
    def of(cls, shared: SharedPosition) -> SharedPositionView:
        return cls(
            asset=shared.asset,
            side=None if shared.side is None else shared.side.value,
            size=str(shared.size),
            quotas=[AccountQuotaView.of(quota) for quota in shared.quotas],
        )


@dataclass(frozen=True)
class AccountStateView:
    """The state of an account read from the exchange at the call (R0.2.2), never its credentials."""

    balance: AmountView
    available_margin: AmountView
    positions: list[AccountPositionView]
    read_at: str
    shared_assets: list[SharedPositionView]

    @classmethod
    def of(cls, state: AccountState) -> AccountStateView:
        return cls(
            balance=AmountView.of(state.balance),
            available_margin=AmountView.of(state.available_margin),
            positions=[AccountPositionView.of(position) for position in state.positions],
            read_at=instant_text(state.read_at),
            shared_assets=[SharedPositionView.of(shared) for shared in state.shared],
        )

from uuid import UUID

from pydantic import BaseModel

from autotrading.domain.accounts.account_state import AccountState
from autotrading.domain.accounts.balance import Balance
from autotrading.domain.accounts.position import Position
from autotrading.domain.accounts.shared_position import AccountQuota, SharedPosition


class AmountResponse(BaseModel):
    # Amounts travel as strings, so no precision is lost on the way (ADR 0018).
    amount: str
    currency: str

    @classmethod
    def of(cls, balance: Balance) -> AmountResponse:
        return cls(amount=str(balance.amount), currency=balance.currency)


class PositionResponse(BaseModel):
    coin: str
    side: str
    size: str
    leverage: int
    entry_price: str
    mark_price: str
    unrealized_pnl: str
    liquidation_price: str | None

    @classmethod
    def of(cls, position: Position) -> PositionResponse:
        liquidation = position.liquidation_price
        return cls(
            coin=position.coin,
            side=position.side.value,
            size=str(position.size),
            leverage=position.leverage,
            entry_price=str(position.entry_price),
            mark_price=str(position.mark_price),
            unrealized_pnl=str(position.unrealized_pnl),
            liquidation_price=None if liquidation is None else str(liquidation),
        )


class AccountQuotaResponse(BaseModel):
    """The quota of a flow on a shared asset: its own side, quantity, entry price and leverage (R1.1.10)."""

    flow_id: UUID
    flow_name: str
    side: str
    size: str
    entry_price: str
    leverage: int

    @classmethod
    def of(cls, quota: AccountQuota) -> AccountQuotaResponse:
        return cls(
            flow_id=quota.flow_id,
            flow_name=quota.flow_name,
            side=quota.side.value,
            size=str(quota.size),
            entry_price=str(quota.entry_price),
            leverage=quota.leverage,
        )


class SharedPositionResponse(BaseModel):
    """The net position of a shared asset, without a side when the quotas cancel each other out, and its quotas."""

    asset: str
    side: str | None
    size: str
    quotas: list[AccountQuotaResponse]

    @classmethod
    def of(cls, shared: SharedPosition) -> SharedPositionResponse:
        return cls(
            asset=shared.asset,
            side=None if shared.side is None else shared.side.value,
            size=str(shared.size),
            quotas=[AccountQuotaResponse.of(quota) for quota in shared.quotas],
        )


class AccountStateResponse(BaseModel):
    """The state of an account read from the exchange at the request (R0.2.2): the same body from worker and API."""

    balance: AmountResponse
    available_margin: AmountResponse
    positions: list[PositionResponse]
    read_at: str
    # Empty from the worker: the quotas are the platform's, not what the exchange shows (R1.1.10).
    shared_assets: list[SharedPositionResponse]

    @classmethod
    def of(cls, state: AccountState) -> AccountStateResponse:
        return cls(
            balance=AmountResponse.of(state.balance),
            available_margin=AmountResponse.of(state.available_margin),
            positions=[PositionResponse.of(position) for position in state.positions],
            read_at=state.read_at.isoformat(),
            shared_assets=[SharedPositionResponse.of(shared) for shared in state.shared],
        )

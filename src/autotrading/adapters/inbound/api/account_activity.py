from pydantic import BaseModel

from autotrading.domain.flows.account_activity import AccountActivity, AccountPosition
from autotrading.domain.flows.capital_history import AccountTransfer


class ActivityPositionResponse(BaseModel):
    # Amounts travel as strings, so no precision is lost on the way (ADR 0018).
    asset: str
    side: str
    size: str
    margin: str
    unrealized_pnl: str
    leverage: int
    entry_price: str
    mark_price: str

    @classmethod
    def of(cls, position: AccountPosition) -> ActivityPositionResponse:
        return cls(
            asset=position.asset,
            side=position.side.value,
            size=str(position.size),
            margin=str(position.margin),
            unrealized_pnl=str(position.unrealized_pnl),
            leverage=position.leverage,
            entry_price=str(position.entry_price),
            mark_price=str(position.mark_price),
        )


class AccountActivityResponse(BaseModel):
    """What the exchange shows of an account, from the worker to the API for the state of its flows (R1.6.1)."""

    currency: str
    balance: str
    available_margin: str
    positions: list[ActivityPositionResponse]
    read_at: str
    # The market price of the assets with quotas of the flows and no position (R1.1.10).
    marks: dict[str, str]

    @classmethod
    def of(cls, activity: AccountActivity) -> AccountActivityResponse:
        return cls(
            currency=activity.currency,
            balance=str(activity.balance),
            available_margin=str(activity.available_margin),
            positions=[ActivityPositionResponse.of(position) for position in activity.positions],
            read_at=activity.read_at.isoformat(),
            marks={asset: str(price) for asset, price in activity.marks.items()},
        )


class AccountTransferResponse(BaseModel):
    """A deposit or a withdrawal of an account, from the worker to the API for its history of the capital (R3.4.2)."""

    transferred_at: str
    amount: str
    direction: str

    @classmethod
    def of(cls, transfer: AccountTransfer) -> AccountTransferResponse:
        return cls(
            transferred_at=transfer.transferred_at.isoformat(),
            amount=str(transfer.amount),
            direction=transfer.direction.value,
        )

"""What the account tools give back: the account created with the balance it starts from, and the margin chosen."""

from dataclasses import dataclass

from autotrading.application.accounts.register_account import AccountRegistration


@dataclass(frozen=True)
class SimulatedAccountView:
    """The account as the registration of the API answers it, never its credentials (R6.6.3)."""

    id: str
    name: str
    exchange: str
    balance: str
    currency: str

    @classmethod
    def of(cls, registration: AccountRegistration) -> SimulatedAccountView:
        account = registration.account
        return cls(
            id=str(account.id.value),
            name=account.name.value,
            exchange=account.exchange.value,
            balance=str(registration.balance.amount),
            currency=registration.balance.currency,
        )


@dataclass(frozen=True)
class AccountMarginView:
    """The margin mode the account has after the choice (R6.3.6)."""

    id: str
    margin_mode: str

from collections.abc import Iterable, Mapping

from autotrading.application.errors import ApplicationError
from autotrading.domain.accounts.account_name import AccountName
from autotrading.domain.accounts.exchange_name import ExchangeName


class UnsupportedExchangeError(ApplicationError):
    status_code = 422

    def __init__(self, exchange: ExchangeName, supported: Iterable[str]) -> None:
        super().__init__("exchange non supportato")
        self.exchange = exchange
        self.supported = tuple(sorted(supported))

    @property
    def details(self) -> Mapping[str, object]:
        return {"supported": list(self.supported)}


class AccountNameInUseError(ApplicationError):
    status_code = 409

    def __init__(self, name: AccountName) -> None:
        super().__init__("nome del conto già in uso")
        self.name = name


class ExchangeRejectedCredentialsError(ApplicationError):
    status_code = 422

    def __init__(self, exchange_message: str) -> None:
        super().__init__("credenziali rifiutate dall'exchange")
        self.exchange_message = exchange_message

    @property
    def details(self) -> Mapping[str, object]:
        return {"exchange_message": self.exchange_message}

    def with_exchange_message(self, exchange_message: str) -> ExchangeRejectedCredentialsError:
        """The same refusal with another text, as when the values of the credentials are masked in it."""
        return ExchangeRejectedCredentialsError(exchange_message)


class CredentialFieldMalformedError(ExchangeRejectedCredentialsError):
    """A value whose shape the exchange can never accept, refused before reaching it with the field it concerns and
    what is wrong in its shape, never a character of it (Bug 387)."""

    def __init__(self, field: str, exchange_message: str) -> None:
        super().__init__(exchange_message)
        self.field = field

    @property
    def details(self) -> Mapping[str, object]:
        return {**super().details, "field": self.field}

    def with_exchange_message(self, exchange_message: str) -> CredentialFieldMalformedError:
        return CredentialFieldMalformedError(self.field, exchange_message)


class ExchangeUnavailableError(ApplicationError):
    status_code = 503

    def __init__(self) -> None:
        super().__init__("exchange non raggiungibile, riprovare")


class AccountNotFoundError(ApplicationError):
    """The same answer for an account that does not exist and for one of another tenant (R0.1.3)."""

    status_code = 404

    def __init__(self) -> None:
        super().__init__("non trovato")


class CredentialsNotOpenedError(ApplicationError):
    """The sealed credentials do not belong to the account asked for, or no key of the installation opens them."""

    status_code = 500

    def __init__(self) -> None:
        super().__init__("credenziali del conto non leggibili")


class WorkerUnavailableError(ApplicationError):
    status_code = 503

    def __init__(self) -> None:
        super().__init__("servizio di esecuzione non raggiungibile, riprovare")


class KeyExpiryReadByAdapterError(ApplicationError):
    """The exchange of the account gives the expiry of its credentials, read at every check: the user cannot give
    another one (R6.2.2, ADR scadenza-delle-chiavi-letta-o-indicata)."""

    status_code = 409

    def __init__(self) -> None:
        super().__init__("la scadenza di queste credenziali la legge l'exchange")


class VirtualBalanceNotHeldError(ApplicationError):
    """The exchange of the account moves real or test funds: it has no virtual balance to give or reset (R6.3.2)."""

    status_code = 409

    def __init__(self) -> None:
        super().__init__("questo exchange non ha un saldo virtuale")


class MarginModeChangeWithOpenActivityError(ApplicationError):
    """The margin mode changes only on an account with nothing open and nothing waiting (R6.3.6)."""

    status_code = 409

    def __init__(self) -> None:
        super().__init__("il margine si cambia solo senza posizioni aperte né ordini in attesa")

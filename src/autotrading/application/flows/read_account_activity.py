from collections.abc import Mapping
from dataclasses import dataclass, replace
from uuid import UUID

from autotrading.application.flows.account_references import reference_of
from autotrading.application.flows.errors import FlowExchangeUnavailableError
from autotrading.application.flows.ports import (
    ActivityReaderPort,
    AssetPricePort,
    FlowLedgerPort,
    ReferenceOpenerPort,
    SealedAddressPort,
)
from autotrading.domain.flows.account_activity import AccountActivity


@dataclass(frozen=True, slots=True)
class QuotaPrices:
    """The quotas of the accounts and the market of each exchange, to value those of an asset the account has no
    position of."""

    ledger: FlowLedgerPort
    markets: Mapping[str, AssetPricePort]


class ReadAccountActivityUseCase:
    """In the worker: what the exchange shows of an account, for the flows of the cycle and for the API (R1.6.1).

    The account is looked up for the tenant, then opened only for the fields its reader asks (ADR 0044). The assets
    with quotas of the flows and no position, as the quotas cancel each other out, come with their market price
    (R1.1.10, ADR aperture-e-chiusure-di-un-flusso-sulla-sua-quota).
    """

    def __init__(
        self,
        accounts: SealedAddressPort,
        opener: ReferenceOpenerPort,
        readers: Mapping[str, ActivityReaderPort],
        prices: QuotaPrices,
    ) -> None:
        self._accounts = accounts
        self._opener = opener
        self._readers = readers
        self._prices = prices

    def execute(self, account_id: UUID) -> AccountActivity:
        sealed = self._accounts.sealed_address(account_id)
        reader = self._readers.get(sealed.exchange)
        if reader is None:
            raise FlowExchangeUnavailableError
        activity = reader.activity(reference_of(self._opener, sealed, reader.reference_fields()))
        return self._with_marks(account_id, sealed.exchange, activity)

    def _with_marks(self, account_id: UUID, exchange: str, activity: AccountActivity) -> AccountActivity:
        quoted = {quota.asset for quota in self._prices.ledger.quotas_of(account_id)}
        unshown = quoted - activity.open_assets
        if not unshown:
            return activity
        market = self._prices.markets.get(exchange)
        if market is None:
            raise FlowExchangeUnavailableError
        return replace(activity, marks=frozendict({asset: market.price_of(asset) for asset in sorted(unshown)}))

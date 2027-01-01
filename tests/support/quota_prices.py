"""The market prices of the quotas the account has no position of, composed on fakes (R1.1.10)."""

from collections.abc import Mapping

from autotrading.application.flows.ports import AssetPricePort, FlowLedgerPort
from autotrading.application.flows.read_account_activity import QuotaPrices
from tests.fakes.flow_ledger import InMemoryFlowLedgerAdapter


def quota_prices(
    ledger: FlowLedgerPort | None = None, markets: Mapping[str, AssetPricePort] | None = None
) -> QuotaPrices:
    """On no recorded quota unless a ledger is given: nothing is priced."""
    return QuotaPrices(ledger or InMemoryFlowLedgerAdapter(), markets or {})

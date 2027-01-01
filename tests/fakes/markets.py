"""Fake of the markets of an exchange: the assets it trades now."""

from decimal import Decimal

from autotrading.application.flows.errors import FlowExchangeUnavailableError

TRADABLE_ASSETS = frozenset({"BTC", "ETH", "SOL"})


class FakeMarketsAdapter:
    """An exchange that trades the assets it was told to, and may be out of reach."""

    def __init__(self, assets: frozenset[str] = TRADABLE_ASSETS) -> None:
        self.assets = assets
        self.reachable = True
        # The market price of each asset a test asks of it, and the prices asked.
        self.prices: dict[str, Decimal] = {}
        self.priced: list[str] = []

    def price_of(self, asset: str) -> Decimal:
        if not self.reachable or asset not in self.prices:
            raise FlowExchangeUnavailableError
        self.priced.append(asset)
        return self.prices[asset]

    def tradable_assets(self) -> frozenset[str]:
        if not self.reachable:
            raise FlowExchangeUnavailableError
        return self.assets

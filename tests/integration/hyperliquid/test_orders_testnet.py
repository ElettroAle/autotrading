"""The orders adapter against the testnet: the market read for an order is public, no account is needed."""

import pytest

from autotrading.adapters.outbound.hyperliquid.orders import HyperliquidOrderExchangeAdapter

pytestmark = pytest.mark.integration


# ADR-prezzo-di-esecuzione-del-simulato-dal-libro-ordini-reale: the market of an order carries the order book read now.
def test_the_market_of_an_order_carries_the_order_book_from_the_best_level_on() -> None:
    market = HyperliquidOrderExchangeAdapter.for_network(testnet=True).order_market("BTC")

    assert market.depth is not None
    assert market.depth.bids
    assert market.depth.asks
    assert market.depth.bids[0].price < market.depth.asks[0].price

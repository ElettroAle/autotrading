"""The closing of the exchange that sent an order, as the tests of its order read it."""

from autotrading.application.orders.close_exchange_position import ExchangeClosing, OffsetClosing


def ordered(closing: ExchangeClosing | OffsetClosing) -> ExchangeClosing:
    assert isinstance(closing, ExchangeClosing)
    return closing

from decimal import Decimal
from typing import NamedTuple

from autotrading.domain.orders.execution import Execution

NOTHING = Decimal(0)


class ExecutionShares(NamedTuple):
    """How an order a flow sent at limit was executed once it is concluded: its average price, what the book took of it
    at its price and what went to the market after its wait (R1.5.6).

    A triple of amounts, in this order: the contexts that tell it take it as it is, with no type of this one.
    """

    average_price: Decimal
    limit_size: Decimal
    market_size: Decimal

    @classmethod
    def of(cls, at_limit: Execution | None, at_market: Execution | None) -> ExecutionShares | None:
        """None for an order the exchange executed nothing of."""
        whole = executed_whole(at_limit, at_market)
        if whole is None:
            return None
        return cls(
            whole.average_price,
            NOTHING if at_limit is None else at_limit.filled_size,
            NOTHING if at_market is None else at_market.filled_size,
        )


def executed_whole(at_limit: Execution | None, at_market: Execution | None) -> Execution | None:
    """What the exchange executed of the order in all, at limit and at the market price."""
    if at_limit is None:
        return at_market
    if at_market is None:
        return at_limit
    return at_limit.joined_with(at_market)

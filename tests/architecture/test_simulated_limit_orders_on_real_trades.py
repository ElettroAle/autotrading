"""ADR-ordini-a-limite-del-simulato-eseguiti-sugli-scambi-reali: the simulated exchange keeps its orders at limit in a
table of its own under row level security and executes them on the real trades.

The order at limit reaches every exchange with the market the use case read to price it. The real trades are a port of
the orders context, read without the access of an account: the adapter of the real market realizes it on the candles of
one minute, the simulated exchange never reads them itself, and only the round that settles the simulated positions
asks for them, so no other scheduled work reads the market for the orders waiting.
"""

import ast
import inspect
from pathlib import Path

from autotrading.adapters.outbound.hyperliquid import orders as hyperliquid_orders
from autotrading.adapters.outbound.hyperliquid.orders import HyperliquidOrderExchangeAdapter
from autotrading.adapters.outbound.sqlalchemy.simulated_exchange import SqlAlchemySimulatedExchangeAdapter
from autotrading.application.orders import ports as order_ports
from tests.support.architecture import SourceModule, source_modules

MIGRATION = Path(__file__).resolve().parents[2] / "migrations" / "versions" / "0067_simulated_limit_orders.py"
TABLE = "simulated_limit_orders"
TRADED_RANGE = "traded_range"
SETTLEMENT = "application/orders/settle_simulated_positions.py"
SETTLEMENT_METHODS = ("watched_since", "execute_waiting")
ONE_MINUTE = "1m"


def _parameters(method: object) -> list[str]:
    return list(inspect.signature(method).parameters)  # type: ignore[arg-type]  # a method of a port or of an adapter


def traded_range_readings(module: SourceModule) -> list[str]:
    """Where a module asks for the real trades of an asset."""
    return [
        f"{module.path}:{node.lineno}"
        for node in ast.walk(module.tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == TRADED_RANGE
    ]


def traded_range_readings_outside_the_settlement(modules: list[SourceModule]) -> list[str]:
    return [
        reading
        for module in modules
        if module.layer == "application" and module.path != SETTLEMENT
        for reading in traded_range_readings(module)
    ]


def test_adr_ordini_a_limite_del_simulato_the_order_at_limit_goes_with_the_market_it_was_priced_on() -> None:
    assert _parameters(order_ports.OrderExchangePort.place_limit_order) == ["self", "access", "order", "market"]
    for adapter in (HyperliquidOrderExchangeAdapter, SqlAlchemySimulatedExchangeAdapter):
        assert _parameters(adapter.place_limit_order) == ["self", "access", "order", "market"], adapter.__name__


def test_adr_ordini_a_limite_del_simulato_the_real_trades_are_a_port_the_real_market_realizes() -> None:
    port = _parameters(order_ports.TradedRangePort.traded_range)

    assert port == ["self", "coin", "since", "now"]
    assert _parameters(HyperliquidOrderExchangeAdapter.traded_range) == port
    assert hyperliquid_orders.ONE_MINUTE == ONE_MINUTE
    assert not hasattr(SqlAlchemySimulatedExchangeAdapter, TRADED_RANGE)


def test_adr_ordini_a_limite_del_simulato_the_simulated_exchange_settles_its_orders_on_the_trades_handed_over() -> None:
    for method in SETTLEMENT_METHODS:
        port = getattr(order_ports.SimulatedSettlementPort, method)
        realized = getattr(SqlAlchemySimulatedExchangeAdapter, method)
        assert _parameters(realized) == _parameters(port), method


def test_adr_ordini_a_limite_del_simulato_only_the_round_of_the_simulated_exchange_reads_the_real_trades() -> None:
    modules = source_modules()
    [settlement] = [module for module in modules if module.path == SETTLEMENT]

    assert traded_range_readings(settlement) != []
    assert traded_range_readings_outside_the_settlement(modules) == []


def test_adr_ordini_a_limite_del_simulato_a_reading_of_the_real_trades_elsewhere_is_found() -> None:
    following = "application/orders/follow_waiting_orders.py"
    reading = SourceModule.parse(
        following,
        "class FollowWaitingOrdersUseCase:\n"
        "    def _traded(self, coin, since, now):\n"
        "        return self._trades.traded_range(coin, since, now)\n",
    )

    assert traded_range_readings_outside_the_settlement([reading]) == [f"{following}:3"]


def test_adr_ordini_a_limite_del_simulato_the_table_of_the_orders_is_of_the_tenant_under_row_level_security() -> None:
    migration = MIGRATION.read_text(encoding="utf-8")

    assert f"ALTER TABLE {TABLE} ENABLE ROW LEVEL SECURITY" in migration
    assert f"ALTER TABLE {TABLE} FORCE ROW LEVEL SECURITY" in migration
    assert f"CREATE POLICY {TABLE}_of_tenant ON {TABLE}" in migration
    assert "WITH CHECK (tenant_id = {TENANT_OF_TRANSACTION})" in migration

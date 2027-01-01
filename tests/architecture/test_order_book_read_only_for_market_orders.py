"""ADR-prezzo-di-esecuzione-del-simulato-dal-libro-ordini-reale: the order book of an asset is read only where an order
is about to be sent at the market price, and reaches the simulated exchange inside the market the use case hands it.

The market with its order book is a second reading of the port that reads the market, without the access of an
account; only the use cases that send an order at the market price ask for it, so the settlement of every round, the
protections and the readings never pay a request for the order book. The order book is a type of the domain the market
carries, and the simulated exchange never reads it itself.
"""

import ast

from tests.support.architecture import SOURCE_ROOT, SourceModule, source_modules

PORTS = "application/orders/ports.py"
MARKET_READER = "MarketReaderPort"
ORDER_MARKET = "order_market"
MARKET = "domain/orders/market.py"
DEPTH_FIELD = "depth"
DEPTH_TYPE = "MarketDepth | None"
SENDING_MARKET_ORDERS = frozenset(
    {
        "application/orders/open_position.py",
        "application/orders/close_exchange_position.py",
        "application/orders/execute_flow_orders.py",
        # The rest of an order at limit goes to the market when its wait ends (ADR
        # ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti).
        "application/orders/follow_waiting_orders.py",
        # The closing of a quota whose stop or take profit the price reached is a market order (ADR
        # stop-delle-quote-sull-exchange-e-sorvegliati).
        "application/orders/guard_quota_stops.py",
    }
)
SETTLEMENT = "application/orders/settle_simulated_positions.py"
SIMULATED_EXCHANGE = "adapters/outbound/sqlalchemy/simulated_exchange.py"


def _module(path: str) -> SourceModule:
    return SourceModule.parse(path, (SOURCE_ROOT / path).read_text(encoding="utf-8"))


def _arguments_of_order_market(module: SourceModule) -> list[list[str]]:
    return [
        [argument.arg for argument in method.args.args[1:]]
        for node in module.tree.body
        if isinstance(node, ast.ClassDef) and node.name == MARKET_READER
        for method in node.body
        if isinstance(method, ast.FunctionDef) and method.name == ORDER_MARKET
    ]


def _annotated_fields(module: SourceModule, class_name: str) -> dict[str, str]:
    return {
        statement.target.id: ast.unparse(statement.annotation)
        for node in module.tree.body
        if isinstance(node, ast.ClassDef) and node.name == class_name
        for statement in node.body
        if isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name)
    }


def order_book_readings(module: SourceModule) -> list[str]:
    """Where a module asks for the market with its order book."""
    return [
        f"{module.path}:{node.lineno}"
        for node in ast.walk(module.tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == ORDER_MARKET
    ]


def order_book_readings_outside_market_orders(modules: list[SourceModule]) -> list[str]:
    return [
        reading
        for module in modules
        if module.layer == "application" and module.path not in SENDING_MARKET_ORDERS
        for reading in order_book_readings(module)
    ]


def classes_reading_the_order_book(module: SourceModule) -> list[str]:
    return [
        f"{module.path}:{method.lineno} {node.name}.{method.name}"
        for node in module.tree.body
        if isinstance(node, ast.ClassDef)
        for method in node.body
        if isinstance(method, ast.FunctionDef) and method.name == ORDER_MARKET
    ]


def test_adr_prezzo_di_esecuzione_del_simulato_dal_libro_ordini_reale_order_book_inside_the_market_read() -> None:
    assert _arguments_of_order_market(_module(PORTS)) == [["coin"]]
    assert _annotated_fields(_module(MARKET), "Market")[DEPTH_FIELD] == DEPTH_TYPE


def test_adr_prezzo_di_esecuzione_del_simulato_dal_libro_ordini_reale_read_only_for_market_orders() -> None:
    modules = source_modules()
    sending = [module for module in modules if module.path in SENDING_MARKET_ORDERS]

    assert sorted(module.path for module in sending if order_book_readings(module)) == sorted(SENDING_MARKET_ORDERS)
    assert order_book_readings_outside_market_orders(modules) == []


def test_adr_prezzo_di_esecuzione_del_simulato_dal_libro_ordini_reale_settlement_with_the_book_violates() -> None:
    settling = SourceModule.parse(
        SETTLEMENT,
        "class SettleSimulatedPositionsUseCase:\n"
        "    def _market_of(self, coin: str) -> Market:\n"
        "        return self._market.order_market(coin)\n",
    )

    assert order_book_readings_outside_market_orders([settling]) == [f"{SETTLEMENT}:3"]


def test_adr_prezzo_di_esecuzione_del_simulato_dal_libro_ordini_reale_simulated_exchange_never_reads_it() -> None:
    reading = SourceModule.parse(
        SIMULATED_EXCHANGE,
        "class SqlAlchemySimulatedExchangeAdapter:\n    def order_market(self, coin: str) -> Market: ...\n",
    )

    assert classes_reading_the_order_book(_module(SIMULATED_EXCHANGE)) == []
    assert classes_reading_the_order_book(reading) == [
        f"{SIMULATED_EXCHANGE}:2 SqlAlchemySimulatedExchangeAdapter.order_market"
    ]

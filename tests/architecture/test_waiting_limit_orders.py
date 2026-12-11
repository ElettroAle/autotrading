"""ADR-ordine-a-limite-in-attesa-registrato-dalla-piattaforma: an order at limit goes to the exchange through three
methods of the port of the orders that every exchange realizes; the platform remembers it in a table of the tenant
under RLS, behind a port of the orders context; only the orders of a cycle of a flow reach the book, so every other
closing stays at the market price; the flows context reads the waiting orders through a port of its own.
"""

import ast
import inspect
from pathlib import Path

import autotrading
from autotrading.adapters.outbound.hyperliquid.orders import HyperliquidOrderExchangeAdapter
from autotrading.adapters.outbound.sqlalchemy.flow_waiting_orders import SqlAlchemyFlowWaitingOrdersAdapter
from autotrading.adapters.outbound.sqlalchemy.simulated_exchange import SqlAlchemySimulatedExchangeAdapter
from autotrading.adapters.outbound.sqlalchemy.waiting_order_repository import SqlAlchemyWaitingOrderRepositoryAdapter
from autotrading.application.flows import ports as flow_ports
from autotrading.application.orders import ports as order_ports

SOURCES = Path(autotrading.__file__).resolve().parent
APPLICATION = SOURCES / "application"
MIGRATION = Path(__file__).resolve().parents[2] / "migrations" / "versions" / "0065_waiting_orders.py"
LIMIT_ORDER_METHODS = ("place_limit_order", "limit_order_state", "cancel_limit_order")
REPOSITORY_METHODS = ("add", "of_account", "waiting_of_flow", "record_filled", "remove")
# The only modules of the application that name what puts an order on the book: the sending itself, the use case that
# remembers the order, and the execution of the orders of a cycle that asks for it.
PLACING = {"place_limit_order": {"orders/ports.py", "orders/sending.py"}}
PLACING_USE_CASE = {"PlaceWaitingOrderUseCase": {"orders/place_waiting_order.py", "orders/execute_flow_orders.py"}}


def _modules_naming(name: str, sources: dict[str, str]) -> set[str]:
    """The modules whose code names the identifier, as an attribute or as a name."""
    found = set()
    for module, source in sources.items():
        nodes = ast.walk(ast.parse(source))
        if any(
            (isinstance(node, ast.Attribute) and node.attr == name)
            or (isinstance(node, ast.Name) and node.id == name)
            or (isinstance(node, ast.FunctionDef | ast.ClassDef | ast.alias) and node.name == name)
            for node in nodes
        ):
            found.add(module)
    return found


def _application_sources() -> dict[str, str]:
    return {
        path.relative_to(APPLICATION).as_posix(): path.read_text(encoding="utf-8") for path in APPLICATION.rglob("*.py")
    }


def test_the_port_of_the_orders_puts_reads_and_cancels_an_order_at_limit() -> None:
    for method in LIMIT_ORDER_METHODS:
        assert callable(getattr(order_ports.OrderExchangePort, method)), method


def test_every_exchange_realizes_the_orders_at_limit_the_simulated_one_included() -> None:
    for adapter in (HyperliquidOrderExchangeAdapter, SqlAlchemySimulatedExchangeAdapter):
        for method in LIMIT_ORDER_METHODS:
            port, realized = getattr(order_ports.OrderExchangePort, method), getattr(adapter, method)
            assert list(inspect.signature(realized).parameters) == list(inspect.signature(port).parameters), (
                adapter.__name__,
                method,
            )


def test_the_waiting_orders_are_remembered_behind_a_port_of_the_orders_context() -> None:
    for method in REPOSITORY_METHODS:
        port = getattr(order_ports.WaitingOrderRepositoryPort, method)
        realized = getattr(SqlAlchemyWaitingOrderRepositoryAdapter, method)
        assert list(inspect.signature(realized).parameters) == list(inspect.signature(port).parameters), method


def test_the_table_of_the_waiting_orders_is_of_the_tenant_under_row_level_security() -> None:
    migration = MIGRATION.read_text(encoding="utf-8")

    assert "ALTER TABLE waiting_orders ENABLE ROW LEVEL SECURITY" in migration
    assert "ALTER TABLE waiting_orders FORCE ROW LEVEL SECURITY" in migration
    assert "CREATE POLICY waiting_orders_of_tenant ON waiting_orders" in migration
    assert "WITH CHECK (tenant_id = {TENANT_OF_TRANSACTION})" in migration


def test_only_the_orders_of_a_cycle_reach_the_book_every_other_closing_stays_at_the_market() -> None:
    sources = _application_sources()

    for name, allowed in (PLACING | PLACING_USE_CASE).items():
        assert _modules_naming(name, sources) == allowed, name


def test_a_module_that_puts_an_order_on_the_book_outside_the_cycle_is_found() -> None:
    sources = {
        "orders/sending.py": "def attempt(exchange):\n    exchange.place_limit_order(1, 2)\n",
        "orders/close_flow_position.py": "def close(exchange):\n    exchange.place_limit_order(1, 2)\n",
        "orders/open_position.py": "def open(exchange):\n    exchange.place_market_order(1, 2, 3)\n",
    }

    assert _modules_naming("place_limit_order", sources) == {"orders/sending.py", "orders/close_flow_position.py"}


def test_the_flows_context_reads_the_waiting_orders_through_a_port_of_its_own() -> None:
    port = flow_ports.FlowWaitingOrdersPort.waiting_of
    realized = SqlAlchemyFlowWaitingOrdersAdapter.waiting_of

    assert list(inspect.signature(realized).parameters) == list(inspect.signature(port).parameters)
    assert "waiting_orders" in flow_ports.OpenPositionRecords.__dataclass_fields__

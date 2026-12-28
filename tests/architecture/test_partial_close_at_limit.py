"""ADR-chiusura-parziale-a-limite-seguita-per-la-sola-parte (Bug 869; R5.4.1, R1.5.6): the order waiting at limit says
whether it closes a part of the position, saved with it; the closing of a part is decided by the same rule of the
domain that tells a part at the market price; what goes to the market of a part not executed in full is decided in one
point of the domain of orders, by the rule that turns a part into the whole position; a closing of a part never closes
the position by itself and a reversal never uses it.
"""

import inspect
from dataclasses import fields
from pathlib import Path
from typing import get_type_hints

from autotrading.adapters.outbound.sqlalchemy import waiting_order_repository
from autotrading.adapters.outbound.sqlalchemy.tables import waiting_orders
from autotrading.application.orders import follow_waiting_orders
from autotrading.application.orders.execute_flow_orders import ExecuteFlowOrdersUseCase
from autotrading.application.orders.place_waiting_order import PlaceWaitingOrderUseCase
from autotrading.domain.orders import held_position
from autotrading.domain.orders.held_position import HeldPosition
from autotrading.domain.orders.limit_order import LimitPlacement
from autotrading.domain.orders.waiting_order import WaitingOrder

SOURCES = Path(__file__).resolve().parents[2] / "src" / "autotrading"
MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations" / "versions"
FIELD = "closes_part"


def modules_containing(text: str) -> set[Path]:
    return {path for path in SOURCES.rglob("*.py") if text in path.read_text("utf-8")}


def test_adr_chiusura_parziale_a_limite_the_waiting_order_says_whether_it_closes_a_part() -> None:
    for owner in (WaitingOrder, LimitPlacement):
        assert get_type_hints(owner)[FIELD] is bool
        assert next(field for field in fields(owner) if field.name == FIELD).default is False


def test_adr_chiusura_parziale_a_limite_the_flag_is_saved_with_the_order_and_false_for_the_rows_before() -> None:
    column = waiting_orders.c[FIELD]
    source = inspect.getsource(waiting_order_repository)

    assert not column.nullable
    assert column.server_default is not None
    assert f'"{FIELD}": order.{FIELD}' in source
    assert f'{FIELD}=row["{FIELD}"]' in source
    (migration,) = [path for path in MIGRATIONS.glob("*.py") if f'"{FIELD}"' in path.read_text("utf-8")]
    assert 'server_default=sa.text("false")' in migration.read_text("utf-8")


def test_adr_chiusura_parziale_a_limite_a_part_is_told_by_the_same_rule_at_the_market_and_at_limit() -> None:
    assert ".takes_part(size)" in inspect.getsource(ExecuteFlowOrdersUseCase)
    assert "position.takes_part(size)" in inspect.getsource(LimitPlacement.closing)
    assert f"{FIELD}=placement.{FIELD}" in inspect.getsource(PlaceWaitingOrderUseCase)


def test_adr_chiusura_parziale_a_limite_the_rest_of_a_part_is_decided_in_one_point_of_the_domain_of_orders() -> None:
    assert modules_containing("def rest_of_part(") == {Path(inspect.getfile(held_position))}
    assert modules_containing("def _part_or_whole(") == {Path(inspect.getfile(held_position))}
    assert "self._part_or_whole(" in inspect.getsource(HeldPosition.closing_size)
    assert "self._part_or_whole(" in inspect.getsource(HeldPosition.rest_of_part)
    callers = {path.name for path in modules_containing(".rest_of_part(")}
    assert callers == {"follow_waiting_orders.py"}


def test_adr_chiusura_parziale_a_limite_a_closing_of_a_part_never_closes_the_position_by_itself() -> None:
    closes = inspect.getsource(follow_waiting_orders._Parts.closes)

    assert f"not order.{FIELD}" in closes
    assert "self.rest_closes_position" in closes


def test_adr_chiusura_parziale_a_limite_a_reversal_never_uses_a_closing_of_a_part() -> None:
    carried = inspect.getsource(PlaceWaitingOrderUseCase._carried_by_closing)

    assert f"not order.{FIELD}" in carried

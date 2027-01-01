import re
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Select, create_engine

from autotrading.adapters.outbound.sqlalchemy.closed_position_repository import row_of as position_row_of
from autotrading.adapters.outbound.sqlalchemy.cycle_repository import row_of as cycle_row_of
from autotrading.adapters.outbound.sqlalchemy.flow_history import (
    closed_position_totals_of,
    closed_position_totals_statement,
    closed_positions_statement,
    cycle_entry_of,
    cycles_statement,
    executions_by_order,
    executions_statement,
    order_entry_of,
    order_totals_of,
    order_totals_statement,
    orders_statement,
    position_entry_of,
)
from autotrading.domain.flows.cycle_record import CycleOutcome, CycleRecord
from autotrading.domain.flows.history import (
    ClosedPositionHistoryTotals,
    HistoryCursor,
    HistoryFilter,
    HistoryQuery,
    OrderExecution,
    OrderHistoryTotals,
)
from autotrading.domain.flows.statistics_period import StatisticsPeriod
from tests.support.history import ACCOUNT, FLOW, TENANT, a_closed_position

# An engine only for its dialect: it never connects.
POSTGRESQL = create_engine("postgresql+psycopg://").dialect
NOW = datetime(2026, 11, 30, 23, 0, tzinfo=UTC)
ORDER = UUID("00000000-0000-4000-8000-0000000000b1")
EVERYTHING = HistoryQuery.of(HistoryFilter(), NOW, None)
NARROW = HistoryQuery.of(
    HistoryFilter(
        flow_id=FLOW,
        account_id=ACCOUNT,
        period=StatisticsPeriod.named(
            "range", datetime(2026, 11, 10, tzinfo=UTC), datetime(2026, 11, 20, 23, 59, tzinfo=UTC)
        ),
        asset="ETH",
        version=2,
    ),
    NOW,
    HistoryCursor(NOW, ORDER),
)


def sql_of(statement: Select[tuple[object, ...]]) -> str:
    """The statement as PostgreSQL reads it, without the casts the dialect adds to every parameter."""
    compiled = str(statement.compile(dialect=POSTGRESQL))
    return " ".join(re.sub(r"::(TIMESTAMP WITH TIME ZONE|[A-Z]+)", "", compiled).split())


def test_the_cycles_without_filters_are_the_recorded_ones_newest_first_one_more_than_the_page() -> None:
    sql = sql_of(cycles_statement(EVERYTHING))

    assert "cycles.outcome IS NOT NULL" in sql
    assert "ORDER BY cycles.planned_at DESC, cycles.flow_id DESC LIMIT" in sql
    assert "flows.account_id" not in sql
    assert "jsonb" not in sql.lower()
    assert cycles_statement(EVERYTHING).compile().params["param_1"] == 51


def test_the_cycles_read_every_filter_and_the_version_in_force_at_their_start() -> None:
    sql = sql_of(cycles_statement(NARROW))

    assert "cycles.flow_id = %(flow_id_1)s" in sql
    assert "flows.account_id = %(account_id_1)s" in sql
    assert "cycles.planned_at >= %(planned_at_1)s AND cycles.planned_at < %(planned_at_2)s" in sql
    assert "(cycles.planned_at, cycles.flow_id) < (%(param_1)s, %(param_2)s)" in sql
    assert "flow_versions.created_at <= coalesce(cycles.started_at, cycles.planned_at)" in sql
    assert (
        "(SELECT (CAST(flow_versions.configuration AS JSONB))[%(param_4)s] AS anon_1 FROM flow_versions"
        " WHERE flow_versions.flow_id = cycles.flow_id"
        " AND flow_versions.created_at <= coalesce(cycles.started_at, cycles.planned_at)"
        " ORDER BY flow_versions.version DESC LIMIT %(param_5)s) ? %(param_6)s"
    ) in sql


def test_the_closed_positions_read_every_filter_by_their_closing_instant() -> None:
    sql = sql_of(closed_positions_statement(NARROW))

    assert "closed_positions.flow_id = %(flow_id_1)s" in sql
    assert "flows.account_id = %(account_id_1)s" in sql
    assert "closed_positions.asset = %(asset_1)s" in sql
    assert "flow_versions.created_at <= closed_positions.closed_at" in sql
    assert "(closed_positions.closed_at, closed_positions.id) < (%(param_2)s, %(param_3)s)" in sql
    assert "ORDER BY closed_positions.closed_at DESC, closed_positions.id DESC" in sql


def test_the_closed_positions_without_filters_only_page() -> None:
    sql = sql_of(closed_positions_statement(EVERYTHING))

    assert "WHERE true ORDER BY" in sql


def test_the_orders_read_every_filter_by_their_creation_instant() -> None:
    sql = sql_of(orders_statement(NARROW))

    assert "orders.flow_id = %(flow_id_1)s" in sql
    assert "orders.account_id = %(account_id_1)s" in sql
    assert "orders.coin = %(coin_1)s" in sql
    assert "flow_versions.created_at <= orders.created_at" in sql
    assert "LEFT OUTER JOIN flows ON flows.id = orders.flow_id" in sql
    assert "ORDER BY orders.created_at DESC, orders.id DESC" in sql


def test_the_orders_without_filters_only_page() -> None:
    sql = sql_of(orders_statement(EVERYTHING))

    assert "WHERE true ORDER BY" in sql


def test_the_executions_of_the_orders_come_oldest_first() -> None:
    sql = sql_of(executions_statement([ORDER]))

    assert "account_fills.order_id IN" in sql
    assert sql.endswith("ORDER BY account_fills.executed_at, account_fills.id")


def test_a_cycle_row_becomes_an_entry_with_flow_and_version() -> None:
    record = CycleRecord(FLOW, NOW, CycleOutcome.SKIPPED)

    entry = cycle_entry_of(cycle_row_of(record, TENANT) | {"flow_name": "alfa", "version": 3})

    assert (entry.flow_name, entry.version, entry.record) == ("alfa", 3, record)


def test_a_position_row_becomes_an_entry_with_its_identifier_and_flow() -> None:
    position = a_closed_position(NOW)

    entry = position_entry_of(position_row_of(position) | {"id": ORDER, "flow_name": "alfa"})

    assert (entry.position_id, entry.flow_name, entry.position) == (ORDER, "alfa", position)


def test_the_executions_are_grouped_by_their_order() -> None:
    fill = {"order_id": ORDER, "executed_at": NOW, "price": Decimal(91000), "size": Decimal("-0.01"), "fee": Decimal(1)}

    found = executions_by_order([fill, fill | {"price": Decimal(91001)}])

    assert found[ORDER] == [
        OrderExecution(NOW, Decimal(91000), Decimal("-0.01"), Decimal(1)),
        OrderExecution(NOW, Decimal(91001), Decimal("-0.01"), Decimal(1)),
    ]
    assert found[FLOW] == []


AN_ORDER_ROW = {
    "id": ORDER,
    "created_at": NOW,
    "account_id": ACCOUNT,
    "account_name": "principale",
    "flow_id": None,
    "flow_name": None,
    "coin": "BTC",
    "direction": "short",
    "reduce_only": True,
    "leverage": 5,
    "requested_size": Decimal("0.01"),
    "status": "PARTIALLY_FILLED",
    "origin": "MANUAL",
    "limit_price": None,
    "quota_entry_price": None,
}


def test_an_order_row_reads_status_and_origin_in_the_words_of_the_orders_context() -> None:
    execution = OrderExecution(NOW, Decimal(91000), Decimal("0.01"), Decimal(1))

    entry = order_entry_of(AN_ORDER_ROW, [execution])

    assert (entry.status, entry.origin, entry.closing) == ("eseguito in parte", "comando manuale", True)
    assert (entry.flow_id, entry.flow_name, entry.account_name) == (None, None, "principale")
    assert (entry.asset, entry.direction, entry.leverage) == ("BTC", "short", 5)
    assert entry.executions == (execution,)
    assert entry.limit_price is None


def test_an_order_row_sent_at_limit_reads_the_price_it_waited_at() -> None:
    # R1.5.7, ADR esecuzione-a-limite-nella-dashboard.
    row = {**AN_ORDER_ROW, "limit_price": Decimal(90000)}

    assert order_entry_of(row, []).limit_price == Decimal(90000)


def test_the_closing_of_a_quota_is_told_as_a_closing_of_the_position_it_closes() -> None:
    # R1.1.10: sent on the side opposite to the quota, not reduce only.
    row = {**AN_ORDER_ROW, "reduce_only": False, "quota_entry_price": Decimal(90000)}

    entry = order_entry_of(row, [])

    assert (entry.closing, entry.direction) == (True, "long")


def where_of(sql: str) -> str:
    """The filters of a statement, between its WHERE and what follows them, whatever the names of the parameters."""
    filters = sql.split(" WHERE ", 1)[1].split(" ORDER BY ", 1)[0]
    return re.sub(r"%\(\w+\)s", "?", filters)


# ADR totali-dello-storico-sul-risultato-filtrato: the totals read the same selection as the page, without its cursor.
def test_the_totals_of_the_closed_positions_sum_the_filters_of_the_page_without_its_cursor() -> None:
    sql = sql_of(closed_position_totals_statement(NARROW))
    page = sql_of(closed_positions_statement(NARROW))

    assert sql.startswith(
        "SELECT coalesce(sum(coalesce(closed_positions.realized_pnl,"
        " closed_positions.margin * closed_positions.leverage"
    )
    assert "coalesce(sum(closed_positions.fees), %(coalesce_" in sql
    assert "FROM closed_positions JOIN flows ON flows.id = closed_positions.flow_id" in sql
    assert where_of(page).startswith(where_of(sql) + " AND (closed_positions.closed_at, closed_positions.id) <")
    assert "ORDER BY" not in sql
    assert "LIMIT" not in sql


def test_the_totals_of_the_orders_sum_the_fees_of_their_executions_with_the_filters_of_the_page() -> None:
    sql = sql_of(order_totals_statement(NARROW))
    page = sql_of(orders_statement(NARROW))

    assert sql.startswith("SELECT coalesce(sum(account_fills.fee), %(coalesce_1)s) AS fees")
    assert "JOIN account_fills ON account_fills.order_id = orders.id" in sql
    assert where_of(page).startswith(where_of(sql) + " AND (orders.created_at, orders.id) <")
    assert "LIMIT" not in sql


def test_the_totals_rows_become_the_totals_of_the_history() -> None:
    positions = closed_position_totals_of({"pnl": Decimal("12.5"), "fees": Decimal("0.84")})
    executions = order_totals_of({"fees": Decimal("1.1")})

    assert positions == ClosedPositionHistoryTotals(Decimal("12.5"), Decimal("0.84"))
    assert executions == OrderHistoryTotals(Decimal("1.1"))

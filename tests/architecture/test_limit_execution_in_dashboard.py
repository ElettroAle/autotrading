"""ADR-esecuzione-a-limite-nella-dashboard: the execution and its wait are fields of their own component of the form
of the flow, the choice in the shared choice field, their info texts with those of the other fields and the default
wait from the API, never computed in the dashboard; the orders at limit still waiting show under the open positions of
the page of the flow, in the shared table, from the reading of the state that gives the positions and with no call of
their own; the order history tells how each order was executed from the limit price the API gives, summing nothing;
the comparison of the versions lists the execution and its wait with the names the API gives them.
"""

import re
from pathlib import Path

DASHBOARD = Path(__file__).resolve().parents[2] / "dashboard" / "src"
OVERVIEW = DASHBOARD / "app" / "routes" / "app" / "flow-overview.tsx"
WAITING_ORDERS = DASHBOARD / "features" / "flow-positions" / "components" / "waiting-orders.tsx"
ORDER_HISTORY = DASHBOARD / "features" / "history" / "components" / "order-history-table.tsx"
CONFIGURATION_ROWS = DASHBOARD / "features" / "flow-versions" / "utils" / "configuration-rows.ts"
EDITOR = DASHBOARD / "features" / "flow-editor"
FLOW_FORM = EDITOR / "components" / "flow-form.tsx"
EXECUTION_FIELDS = EDITOR / "components" / "execution-fields.tsx"
FORM_VALUES = EDITOR / "utils" / "flow-form.ts"
FIELD_INFO_TEXTS = ("FLOW_FIELD_INFO.execution", "FLOW_FIELD_INFO.limitWait")
# The default wait worked out in the dashboard: the rule of the cycle interval belongs to the API.
OWN_DEFAULT = re.compile(r"Math\.min\(|(?<!\d)240(?!\d)")
POSITIONS, ORDERS = "<CurrentOpenPositions flowId={flowId} />", "<WaitingOrders flowId={flowId} />"
# A call to the API from the component: it would read the orders apart from the state of the flow.
OWN_CALL = re.compile(r"useApiClient|useQuery\(|\bfetch\(")
# Quantities summed in the dashboard: the two parts of an order would become one row, a rule the API does not give.
AGGREGATION = re.compile(r"\.reduce\(|sumOfAmounts|\+=")
COMPARED_PARTS = ("esecuzione", "tempo di attesa")


def execution_fields_violations(form: str, fields: str, values: str) -> list[str]:
    """What keeps the execution a field group of the form like the others, with the rules left to the API."""
    found = []
    if "<ExecutionFields />" not in form:
        found.append("the form of the flow does not mount the fields of the execution")
    if "<SelectField" not in fields:
        found.append("the execution is not chosen in the shared choice field")
    found.extend(
        f"a field of the execution does not take its info text {text}"
        for text in FIELD_INFO_TEXTS
        if text not in fields
    )
    if "default_limit_wait_minutes" not in values or OWN_DEFAULT.search(fields + values):
        found.append("the default wait does not come from the API")
    if "'execution.limit_wait_minutes'" not in values:
        found.append("a refusal of the wait has no field of the form to show beside")
    return found


def waiting_orders_violations(overview: str, component: str) -> list[str]:
    """What keeps the orders still waiting under the open positions, in the shared table, on the same reading."""
    found = []
    if not 0 <= overview.find(POSITIONS) < overview.find(ORDERS):
        found.append("the orders still waiting are not under the open positions of the page of the flow")
    if "useFlowState(" not in component or OWN_CALL.search(component):
        found.append("the orders still waiting are not read from the state of the flow that gives the positions")
    if "<DataTable" not in component:
        found.append("the orders still waiting are not in the shared table")
    return found


def order_history_violations(table: str) -> list[str]:
    """What keeps the execution of an order as the API gives it."""
    found = []
    if "header: 'Esecuzione'" not in table or "limit_price" not in table:
        found.append("the order history does not tell the execution from the limit price of the API")
    if AGGREGATION.search(table):
        found.append("the order history sums quantities the API does not sum")
    return found


def comparison_violations(rows: str) -> list[str]:
    return [f"the comparison does not list the part {part}" for part in COMPARED_PARTS if f"part: '{part}'" not in rows]


def test_adr_esecuzione_a_limite_nella_dashboard_the_execution_is_a_field_group_of_the_form_of_the_flow() -> None:
    found = execution_fields_violations(
        FLOW_FORM.read_text(encoding="utf-8"),
        EXECUTION_FIELDS.read_text(encoding="utf-8"),
        FORM_VALUES.read_text(encoding="utf-8"),
    )

    assert found == []


def test_adr_esecuzione_a_limite_nella_dashboard_an_execution_with_its_own_rules_and_texts_is_found() -> None:
    fields = '<select {...register("execution.mode")} /><InputField info="Minuti di attesa" />'
    values = "limit_wait_minutes: String(Math.min(240, flow.cycle_minutes)),"

    assert execution_fields_violations("<TrailingStopFields />", fields, values) == [
        "the form of the flow does not mount the fields of the execution",
        "the execution is not chosen in the shared choice field",
        "a field of the execution does not take its info text FLOW_FIELD_INFO.execution",
        "a field of the execution does not take its info text FLOW_FIELD_INFO.limitWait",
        "the default wait does not come from the API",
        "a refusal of the wait has no field of the form to show beside",
    ]


def test_adr_esecuzione_a_limite_nella_dashboard_the_waiting_orders_are_under_the_open_positions() -> None:
    found = waiting_orders_violations(OVERVIEW.read_text(encoding="utf-8"), WAITING_ORDERS.read_text(encoding="utf-8"))

    assert found == []


def test_adr_esecuzione_a_limite_nella_dashboard_orders_read_apart_in_a_table_of_their_own_are_found() -> None:
    overview = f"{ORDERS}\n{POSITIONS}"
    component = "const api = useApiClient();\nreturn <table>{orders.map(row)}</table>;"

    assert waiting_orders_violations(overview, component) == [
        "the orders still waiting are not under the open positions of the page of the flow",
        "the orders still waiting are not read from the state of the flow that gives the positions",
        "the orders still waiting are not in the shared table",
    ]


def test_adr_esecuzione_a_limite_nella_dashboard_the_order_history_tells_the_execution_of_the_api() -> None:
    assert order_history_violations(ORDER_HISTORY.read_text(encoding="utf-8")) == []


def test_adr_esecuzione_a_limite_nella_dashboard_an_order_history_that_sums_the_parts_is_found() -> None:
    table = "const executed = order.executions.reduce((sum, each) => sum + Number(each.size), 0);"

    assert order_history_violations(table) == [
        "the order history does not tell the execution from the limit price of the API",
        "the order history sums quantities the API does not sum",
    ]


def test_adr_esecuzione_a_limite_nella_dashboard_the_comparison_lists_execution_and_wait() -> None:
    assert comparison_violations(CONFIGURATION_ROWS.read_text(encoding="utf-8")) == []


def test_adr_esecuzione_a_limite_nella_dashboard_a_comparison_without_the_wait_is_found() -> None:
    rows = "{ part: 'esecuzione', value: EXECUTION_LABELS[configuration.execution.mode] },"

    assert comparison_violations(rows) == ["the comparison does not list the part tempo di attesa"]

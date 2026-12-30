"""Each reading tool answers what the reading of the API answers, on the same use case of the tenant."""

from collections.abc import Mapping
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

import pytest

from autotrading.adapters.inbound.mcp.reading_filters import OperationFilters
from autotrading.adapters.inbound.mcp.source_views import SourceParameterChoiceView, SourceParameterView
from autotrading.domain.flows.closed_position import ClosedPosition, CloseReason, PositionEnd
from autotrading.domain.flows.equity_reading import EquityReading
from autotrading.domain.flows.equity_snapshot import EquitySnapshot
from autotrading.domain.flows.ledger import Execution, FundingPayment
from autotrading.domain.flows.memory_entry import AssetMemory, MemoryEntry, MemoryOutcome
from autotrading.domain.flows.operations import OperationCursor, OperationSource, OperationsQuery
from autotrading.domain.flows.recorded_decision import DecisionAction
from autotrading.domain.flows.trade_side import TradeSide
from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.flow_link import FlowLink
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.order import OrderOrigin, OrderSource
from autotrading.domain.orders.waiting_order import WaitingOrder
from autotrading.domain.sources.source_parameter import ParameterChoice, SourceParameter
from tests.fakes.equity_readings import InMemoryEquityReadingRepositoryAdapter
from tests.fakes.equity_snapshots import InMemoryEquitySnapshotRepositoryAdapter
from tests.fakes.sources import FakeSentimentAdapter
from tests.support.activity import a_position, an_activity
from tests.support.api_session import ApiSession
from tests.support.flow_cycles import FlowCycles, at
from tests.support.flows import a_flow, account_id_of
from tests.support.json_values import json_array, json_at, json_object, json_objects
from tests.support.ledger_rows import NOON, an_execution, record
from tests.support.mcp_session import McpSession, body_of
from tests.support.platform import Platform
from tests.support.simulated_exchange_steps import open_long, register_simulated
from tests.support.source_keys import API_KEY

PARAMETER_FIELDS = {
    "name",
    "label",
    "kind",
    "default",
    "minimum",
    "maximum",
    "choices",
    "maximum_values",
    "description",
}


class Flows:
    """Two flows of anna, one with a cycle, a closed position and an open one, read by the server and by the API."""

    def __init__(self) -> None:
        self.cycles = FlowCycles()
        self.alfa = self.cycles.add_flow("anna", "alfa", assets=("BTC",))
        self.cycles.add_flow("anna", "beta", assets=("ETH",))
        self.cycles.run("alfa", "10:00")
        platform = self.cycles.platform
        platform.account_activity.activities[self.alfa.assigned_account_id] = an_activity(
            positions=(a_position("BTC", margin=Decimal(20), unrealized_pnl=Decimal(2), mark_price=Decimal(102)),)
        )
        closed_at = at("09:00")
        platform.closed_positions.positions.append(
            ClosedPosition(
                tenant_id=self.alfa.tenant_id,
                flow_id=self.alfa.id,
                asset="BTC",
                side=TradeSide.SHORT,
                leverage=3,
                margin=Decimal(30),
                opening=PositionEnd(Decimal(100), closed_at - timedelta(minutes=30)),
                closing=PositionEnd(Decimal(98), closed_at),
                fees=Decimal("0.1"),
                reason=CloseReason.AGENT,
            )
        )
        self.mcp = McpSession(platform)
        self.api = ApiSession(platform)
        self.flow_id = str(self.alfa.id.value)

    def read(self, tool: str, arguments: Mapping[str, object] | None = None) -> dict[str, object]:
        result = self.mcp.call_as("anna", tool, arguments)
        assert not result.is_error, body_of(result)
        return body_of(result)

    def shown(self, path: str) -> object:
        answer = self.api.get_as("anna", path)
        assert answer.status_code == 200, answer.text
        return answer.json()


@pytest.fixture(scope="module")
def flows() -> Flows:
    return Flows()


def test_the_list_of_the_flows_is_the_overview_of_the_api(flows: Flows) -> None:
    assert flows.read("list_flows")["flows"] == flows.shown("/flows/overview")


def test_the_list_of_the_flows_takes_the_period(flows: Flows) -> None:
    assert flows.read("list_flows", {"period": "24h"})["flows"] == flows.shown("/flows/overview?period=24h")


def test_a_flow_is_read_with_its_configuration(flows: Flows) -> None:
    flow = flows.read("get_flow", {"flow_id": flows.flow_id})
    shown = flows.shown(f"/flows/{flows.flow_id}")
    assert isinstance(shown, dict)

    assert {name: value for name, value in flow.items()} == {
        name: value for name, value in shown.items() if name != "system_prompt_placeholders"
    }


def test_the_state_of_a_flow_is_the_state_of_the_api(flows: Flows) -> None:
    assert flows.read("read_flow_state", {"flow_id": flows.flow_id}) == flows.shown(f"/flows/{flows.flow_id}/state")


def test_the_closed_positions_take_the_filters(flows: Flows) -> None:
    arguments = {"flow_id": flows.flow_id, "filters": {"side": "short", "result": "vinta"}}

    page = flows.read("list_closed_positions", arguments)

    assert page == flows.shown(f"/flows/{flows.flow_id}/closed-positions?side=short&result=vinta")
    assert page["total"] == 1


def test_the_cycles_take_the_filters(flows: Flows) -> None:
    page = flows.read("list_cycles", {"flow_id": flows.flow_id, "filters": {"outcome": "concluso"}})

    assert page == flows.shown(f"/flows/{flows.flow_id}/cycles?outcome=concluso")
    assert page["total"] == 1


def test_a_cycle_is_read_with_the_decisions_of_the_agent(flows: Flows) -> None:
    detail = flows.read("read_cycle", {"flow_id": flows.flow_id, "planned_at": "2026-11-12T10:00:00Z"})
    shown = flows.shown(f"/flows/{flows.flow_id}/cycles/2026-11-12T10:00:00Z")
    assert isinstance(shown, dict)

    assert detail == {name: value for name, value in shown.items() if name != "cost"}
    assert "decisione dell'agente" in json_array(detail["steps"])


def test_a_cycle_is_read_with_the_memory_the_agent_received_as_the_api_gives_it() -> None:
    flows = Flows()
    records = flows.cycles.platform.cycles.records
    entry = MemoryEntry(
        at("09:00"),
        "BTC",
        DecisionAction.OPEN,
        TradeSide.LONG,
        Decimal("95000.5"),
        "rottura",
        "sotto 94000",
        MemoryOutcome(Decimal("12.5"), realized=False, course="aperta da 1 ora"),
    )
    records[0] = replace(records[0], memory=(AssetMemory("BTC", (entry,)),))

    detail = flows.read("read_cycle", {"flow_id": flows.flow_id, "planned_at": "2026-11-12T10:00:00Z"})
    shown = flows.shown(f"/flows/{flows.flow_id}/cycles/2026-11-12T10:00:00Z")

    assert detail["memory"] == json_at(shown, "memory")
    assert json_at(detail, "memory", 0, "entries", 0, "price") == "95000.5"
    assert json_at(detail, "memory", 0, "entries", 0, "outcome", "course") == "aperta da 1 ora"


def test_the_memory_of_a_flow_is_the_memory_of_the_api() -> None:
    flows = Flows()
    off = flows.read("read_flow_memory", {"flow_id": flows.flow_id})
    modified = flows.mcp.call_as(
        "anna", "modify_flow", {"flow_id": flows.flow_id, "modification": {"memory": {"active": True}}}
    )
    assert not modified.is_error, body_of(modified)

    on = flows.read("read_flow_memory", {"flow_id": flows.flow_id})

    assert off == {"active": False, "assets": []}
    assert on == flows.shown(f"/flows/{flows.flow_id}/memory")
    assert (on["active"], [asset["asset"] for asset in json_objects(on["assets"])]) == (True, ["BTC"])


def test_the_tools_leave_the_motive_whole_and_remember_every_decision_as_the_api() -> None:
    flows = Flows()
    memory = {"active": True, "unlimited_text_length": True, "all_decisions": True}

    modified = flows.mcp.call_as("anna", "modify_flow", {"flow_id": flows.flow_id, "modification": {"memory": memory}})

    assert not modified.is_error, body_of(modified)
    changed = json_object(body_of(modified)["memory"])
    assert (changed["text_length"], changed["all_decisions"]) == (None, True)
    shown = flows.shown(f"/flows/{flows.flow_id}")
    assert isinstance(shown, dict)
    assert shown["memory"] == changed


def test_the_statistics_are_those_of_the_api(flows: Flows) -> None:
    statistics = flows.read("read_flow_statistics", {"flow_id": flows.flow_id})

    assert statistics == flows.shown(f"/flows/{flows.flow_id}/statistics")
    assert statistics["won"] == 1


def test_the_ranking_is_the_ranking_of_the_api(flows: Flows) -> None:
    assert flows.read("rank_flows")["flows"] == flows.shown("/flows/ranking")


def test_the_accounts_are_read_without_their_credentials(flows: Flows) -> None:
    (account,) = json_array(flows.read("list_accounts")["accounts"])
    (shown,) = json_objects(flows.shown("/accounts"))

    assert account == {
        name: shown[name]
        for name in (
            "id",
            "name",
            "exchange",
            "network",
            "allocated_capital",
            "currency",
            "max_direction_exposure_percent",
            "margin_mode",
        )
    }


def test_the_limit_of_consecutive_losses_and_its_blocks_are_those_of_the_api() -> None:
    # R5.5.2, ADR controllo-delle-riaperture-dopo-perdite-consecutive.
    flows = Flows()
    limit = {"max_consecutive_losses": 1, "loss_window_hours": 24, "block_minutes": 600}
    modified = flows.mcp.call_as(
        "anna", "modify_flow", {"flow_id": flows.flow_id, "modification": {"consecutive_loss_limit": limit}}
    )
    assert not modified.is_error, body_of(modified)
    flows.cycles.platform.closed_positions.positions[0] = replace(
        flows.cycles.platform.closed_positions.positions[0], fees=Decimal(5)
    )
    flows.cycles.platform.now = at("10:00")

    state = flows.read("read_flow_state", {"flow_id": flows.flow_id})

    assert body_of(modified)["consecutive_loss_limit"] == {**limit, "count_scope": "asset"}
    assert state == flows.shown(f"/flows/{flows.flow_id}/state")
    assert [block["text"] for block in json_objects(state["reopening_blocks"])] == [
        "riaperture short su BTC ferme fino alle 19:00: 1 perdita consecutiva"
    ]


def test_the_option_of_the_exposure_of_the_account_is_that_of_the_api() -> None:
    # R5.5.5, ADR esposizione-degli-altri-flussi-nel-contesto-dell-agente.
    flows = Flows()
    modified = flows.mcp.call_as(
        "anna", "modify_flow", {"flow_id": flows.flow_id, "modification": {"account_exposure_for_agent": True}}
    )
    assert not modified.is_error, body_of(modified)

    assert body_of(modified)["account_exposure_for_agent"] is True
    assert flows.read("get_flow", {"flow_id": flows.flow_id})["account_exposure_for_agent"] is True


def test_the_option_of_the_fees_is_that_of_the_api() -> None:
    # R5.5.6, ADR costo-di-andata-e-ritorno-nel-contesto-dell-agente.
    flows = Flows()
    modified = flows.mcp.call_as(
        "anna", "modify_flow", {"flow_id": flows.flow_id, "modification": {"fees_for_agent": True}}
    )
    assert not modified.is_error, body_of(modified)

    assert body_of(modified)["fees_for_agent"] is True
    assert flows.read("get_flow", {"flow_id": flows.flow_id})["fees_for_agent"] is True


def test_the_option_of_the_partial_close_is_that_of_the_api() -> None:
    # R5.4.1, ADR chiusura-parziale-in-percentuale.
    flows = Flows()
    modified = flows.mcp.call_as(
        "anna", "modify_flow", {"flow_id": flows.flow_id, "modification": {"partial_close": True}}
    )
    assert not modified.is_error, body_of(modified)

    assert body_of(modified)["partial_close"] is True
    assert flows.read("get_flow", {"flow_id": flows.flow_id})["partial_close"] is True


def test_the_execution_and_its_wait_are_those_of_the_api() -> None:
    # R1.5.6, ADR esecuzione-a-limite-nella-configurazione-del-flusso.
    flows = Flows()
    created = flows.read("get_flow", {"flow_id": flows.flow_id})
    modified = flows.mcp.call_as(
        "anna",
        "modify_flow",
        {"flow_id": flows.flow_id, "modification": {"execution": {"mode": "limit", "limit_wait_minutes": 10}}},
    )
    assert not modified.is_error, body_of(modified)
    read = flows.read("get_flow", {"flow_id": flows.flow_id})

    # The default wait is the one the flow would take at limit without one: who configures it reads it first (R1.5.7).
    at_limit = {"mode": "limit", "limit_wait_minutes": 10, "default_limit_wait_minutes": 15}
    assert created["execution"] == {"mode": "market", "limit_wait_minutes": None, "default_limit_wait_minutes": 15}
    assert body_of(modified)["execution"] == at_limit
    assert read["execution"] == at_limit


def test_the_start_time_is_that_of_the_api_and_refused_with_the_same_rule() -> None:
    # R1.1.9, ADR orario-fisso-dei-cicli-sulla-griglia-dall-epoca.
    flows = Flows()
    created = flows.read("get_flow", {"flow_id": flows.flow_id})
    modified = flows.mcp.call_as(
        "anna", "modify_flow", {"flow_id": flows.flow_id, "modification": {"cycle_start_time": "00:00"}}
    )
    assert not modified.is_error, body_of(modified)
    refused = flows.mcp.call_as(
        "anna", "modify_flow", {"flow_id": flows.flow_id, "modification": {"cycle_minutes": 50}}
    )
    removed = flows.mcp.call_as(
        "anna", "modify_flow", {"flow_id": flows.flow_id, "modification": {"remove": ["cycle_start_time"]}}
    )

    assert created["cycle_start_time"] is None
    assert body_of(modified)["cycle_start_time"] == "00:00"
    assert refused.is_error
    assert body_of(refused)["detail"] == "con un orario di partenza l'intervallo divide 24 ore o ne è un multiplo"
    assert body_of(refused)["field"] == "cycle_start_time"
    assert body_of(removed)["cycle_start_time"] is None
    assert flows.read("get_flow", {"flow_id": flows.flow_id})["cycle_start_time"] is None


class Ledger:
    """A flow of anna with rows in its ledger and a simulated account with a long, read by the server and the API."""

    def __init__(self) -> None:
        self.platform = Platform()
        self.platform.offers_simulated_exchange()
        self.flow = a_flow(self.platform.tenant_of("anna"), account_id=account_id_of(self.platform, "anna"))
        self.platform.flows.flows.append(self.flow)
        self.flow_id = str(self.flow.id.value)
        self.simulated_id = str(register_simulated(self.platform, "anna", Decimal(8000)).id.value)
        self.mcp = McpSession(self.platform)
        self.api = ApiSession(self.platform)

    def records(self, *executions: Execution, funding: tuple[FundingPayment, ...] = ()) -> None:
        record(self.platform, self.flow.assigned_account_id, self.flow.id, *executions, funding=funding)

    def read(self, tool: str, arguments: Mapping[str, object] | None = None) -> dict[str, object]:
        result = self.mcp.call_as("anna", tool, arguments)
        assert not result.is_error, body_of(result)
        return body_of(result)

    def shown(self, path: str) -> object:
        answer = self.api.get_as("anna", path)
        assert answer.status_code == 200, answer.text
        return answer.json()


@pytest.fixture
def ledger() -> Ledger:
    return Ledger()


def test_the_state_of_an_account_is_the_state_of_the_api_with_the_instant_in_utc(ledger: Ledger) -> None:
    open_long(ledger.platform, "anna")

    state = ledger.read("read_account_state", {"account_id": ledger.simulated_id})

    shown = ledger.shown(f"/accounts/{ledger.simulated_id}/state")
    assert state == json_object(shown) | {"read_at": "2026-11-10T11:59:59Z"}
    [position] = json_objects(state["positions"])
    assert (position["coin"], position["side"], position["size"], position["leverage"]) == ("BTC", "long", "0.002", 1)
    assert json_at(state, "balance", "currency") == "USDC"


def test_the_state_of_an_account_without_positions_has_none(ledger: Ledger) -> None:
    state = ledger.read("read_account_state", {"account_id": ledger.simulated_id})

    assert state["positions"] == []
    assert state["balance"] == {"amount": "8000", "currency": "USDC"}
    assert state["available_margin"] == {"amount": "8000", "currency": "USDC"}


def test_the_state_of_an_account_of_another_tenant_is_not_found(ledger: Ledger) -> None:
    result = ledger.mcp.call_as("bruno", "read_account_state", {"account_id": ledger.simulated_id})

    assert result.is_error
    assert body_of(result)["status"] == 404


def test_the_operations_of_a_flow_are_those_of_the_api(ledger: Ledger) -> None:
    ledger.records(
        an_execution("acquisto", Decimal(2), NOON),
        an_execution("vendita", Decimal("-0.5"), NOON + timedelta(minutes=1)),
        funding=(FundingPayment("BTC", Decimal("-0.25"), NOON + timedelta(minutes=2)),),
    )

    page = ledger.read("list_flow_operations", {"flow_id": ledger.flow_id})

    assert page == ledger.shown(f"/flows/{ledger.flow_id}/operations")
    assert [(row["kind"], row["side"], row["size"]) for row in json_objects(page["operations"])] == [
        ("funding", None, None),
        ("ordine_flusso", "vendita", "0.5"),
        ("ordine_flusso", "acquisto", "2"),
    ]
    assert json_at(page, "operations", 0, "occurred_at") == "2026-11-12T12:02:00Z"
    assert page["totals"] == {"count": 3, "realized_pnl": "6", "fees": "0.2", "funding": "-0.25"}
    assert page["next"] is None


def test_the_operations_take_the_asset_and_the_period(ledger: Ledger) -> None:
    ledger.records(
        an_execution("prima", Decimal(1), NOON - timedelta(hours=1)),
        an_execution("dentro", Decimal(1), NOON),
        an_execution("altro-asset", Decimal(1), NOON, asset="ETH"),
        an_execution("alla-fine", Decimal(1), NOON + timedelta(hours=1)),
    )
    filters = {"asset": "BTC", "since": "2026-11-12T12:00:00Z", "until": "2026-11-12T13:00:00Z"}

    page = ledger.read("list_flow_operations", {"flow_id": ledger.flow_id, "filters": filters})

    period = "asset=BTC&from=2026-11-12T12:00:00Z&to=2026-11-12T13:00:00Z"
    assert page == ledger.shown(f"/flows/{ledger.flow_id}/operations?{period}")
    assert json_at(page, "totals", "count") == 1


def test_the_reference_of_the_next_page_is_the_one_of_the_api_and_reads_the_rows_left(ledger: Ledger) -> None:
    ledger.records(*(an_execution(f"f-{minute}", Decimal(1), NOON + timedelta(minutes=minute)) for minute in range(51)))

    first = ledger.read("list_flow_operations", {"flow_id": ledger.flow_id})
    second = ledger.read("list_flow_operations", {"flow_id": ledger.flow_id, "after": first["next"]})

    assert first["next"] == json_at(ledger.shown(f"/flows/{ledger.flow_id}/operations"), "next")
    assert (len(json_array(first["operations"])), len(json_array(second["operations"])), second["next"]) == (
        50,
        1,
        None,
    )
    assert second == ledger.shown(f"/flows/{ledger.flow_id}/operations?after={first['next']}")
    assert json_at(first, "totals", "count") == json_at(second, "totals", "count") == 51


def test_a_reference_the_platform_did_not_give_is_an_error_result(ledger: Ledger) -> None:
    result = ledger.mcp.call_as("anna", "list_flow_operations", {"flow_id": ledger.flow_id, "after": "non-valido"})

    assert result.is_error
    assert (body_of(result)["status"], body_of(result)["detail"]) == (422, "pagina delle operazioni non valida")


def test_the_operations_of_a_flow_of_another_tenant_are_not_found(ledger: Ledger) -> None:
    result = ledger.mcp.call_as("bruno", "list_flow_operations", {"flow_id": ledger.flow_id})

    assert result.is_error
    assert body_of(result)["status"] == 404


@pytest.mark.parametrize("tool", ["read_account_state", "list_flow_operations"])
def test_the_readings_of_accounts_and_operations_only_read(ledger: Ledger, tool: str) -> None:
    [found] = [each for each in ledger.mcp.tools_as("anna") if each.name == tool]

    assert found.annotations is not None
    assert found.annotations.read_only_hint is True


def test_the_filters_of_the_operations_are_the_query_of_the_use_case() -> None:
    cursor = OperationCursor(NOON, OperationSource.EXECUTION, 7)

    query = OperationFilters("ETH", NOON, NOON + timedelta(hours=1)).query(cursor)

    assert query == OperationsQuery("ETH", NOON, NOON + timedelta(hours=1), cursor)
    assert OperationFilters().query(None) == OperationsQuery()


def offer_paid_sentiment(platform: Platform) -> None:
    systems = platform.source_systems
    paid = FakeSentimentAdapter("LunarCrush", configuration_fields=(API_KEY,))
    platform.source_systems = replace(systems, sentiments=(*systems.sentiments, paid))


def as_the_tool_names(parameter: dict[str, object]) -> dict[str, object]:
    """A parameter of the API as the tool gives it: its key is its name."""
    return {"name": parameter["key"]} | {field: value for field, value in parameter.items() if field != "key"}


def as_the_tool_offers(adapter: dict[str, object]) -> dict[str, object]:
    """An adapter of the API as the tool gives it: no field of configuration, and whether it is activatable."""
    return {
        "name": adapter["name"],
        "description": adapter["description"],
        "parameters": [as_the_tool_names(each) for each in json_objects(adapter["parameters"])],
        "offers_history": adapter["offers_history"],
        "available": adapter["configured"] is not False,
        "unavailable_reason": adapter["unavailable_reason"],
    }


def test_the_sources_are_those_of_the_api_without_the_fields_of_configuration(ledger: Ledger) -> None:
    offer_paid_sentiment(ledger.platform)

    sources = ledger.read("list_sources")["sources"]

    assert sources == [
        source
        | {
            "parameters": [as_the_tool_names(each) for each in json_objects(source["parameters"])],
            "adapters": [as_the_tool_offers(each) for each in json_objects(source["adapters"])],
        }
        for source in json_objects(ledger.shown("/sources"))
    ]
    assert [source["name"] for source in sources] == ["indicatori", "pivot", "forecast", "sentiment", "notizie"]


def test_an_adapter_the_user_did_not_configure_is_not_available_and_says_why(ledger: Ledger) -> None:
    offer_paid_sentiment(ledger.platform)

    [sentiment] = [each for each in json_objects(ledger.read("list_sources")["sources"]) if each["name"] == "sentiment"]

    availability = {
        each["name"]: (each["available"], each["unavailable_reason"]) for each in json_objects(sentiment["adapters"])
    }
    assert availability["alternative.me"] == (True, None)
    assert availability["LunarCrush"] == (False, "configura l'adapter LunarCrush in Impostazioni \u203a Chiavi")


def test_a_number_and_a_list_parameter_are_given_with_their_range_and_default(ledger: Ledger) -> None:
    sources = json_objects(ledger.read("list_sources")["sources"])

    parameters = [each for source in sources for each in json_objects(source["parameters"])]
    assert {each["kind"] for each in parameters} == {"number", "list"}
    assert all(set(each) == PARAMETER_FIELDS for each in parameters)
    assert all(isinstance(each["default"], list) == (each["kind"] == "list") for each in parameters)


def test_the_view_of_a_parameter_with_choices_gives_them() -> None:
    choices = (ParameterChoice(4, "4 ore"), ParameterChoice(24, "1 giorno"))
    parameter = SourceParameter.of_choices("orizzonte", "Orizzonte", default=4, choices=choices, description="d")

    view = SourceParameterView.of(parameter)

    assert (view.name, view.kind, view.default, view.maximum_values) == ("orizzonte", "number", 4, None)
    assert view.choices == [SourceParameterChoiceView(4, "4 ore"), SourceParameterChoiceView(24, "1 giorno")]


def test_the_orders_of_a_flow_still_waiting_are_those_of_the_api() -> None:
    # R1.5.6, ADR ordine-a-limite-in-attesa-registrato-dalla-piattaforma.
    flows = Flows()
    source = OrderSource(OrderOrigin.FLOW, flow=FlowLink(flows.alfa.id.value, at("10:00"), "ETH"))
    order = LimitOrder("ETH", Direction.SHORT, Decimal("0.5"), Decimal(3000))
    waiting = WaitingOrder(flows.alfa.assigned_account_id, source, 2, order, at("14:00"))
    flows.cycles.platform.waiting_orders.orders.append((flows.alfa.tenant_id, waiting))

    state = flows.read("read_flow_state", {"flow_id": flows.flow_id})

    assert state == flows.shown(f"/flows/{flows.flow_id}/state")
    assert [(order["asset"], order["side"], order["kind"]) for order in json_objects(state["waiting_orders"])] == [
        ("ETH", "vendita", "apertura")
    ]


def test_the_equity_curve_is_the_detailed_curve_of_the_api(flows: Flows) -> None:
    value = EquityReading(flows.alfa.id.value, at("10:05"), Decimal("305.5"))
    platform = flows.cycles.platform
    InMemoryEquityReadingRepositoryAdapter(platform.equity_readings, flows.alfa.tenant_id).record((value,))
    cycle = EquitySnapshot(flows.alfa.id.value, at("10:00"), Decimal(300), *(Decimal(0),) * 4)
    InMemoryEquitySnapshotRepositoryAdapter(platform.equity_snapshots, flows.alfa.tenant_id).record(cycle)
    flows.cycles.clock.current = at("10:10")
    platform.now = at("10:10")

    equity = flows.read("read_flow_equity", {"flow_id": flows.flow_id})

    assert equity == flows.shown(f"/flows/{flows.flow_id}/equity?detail=true")
    assert [point["cycle"] for point in json_objects(equity["points"])] == [True, False]


def test_the_equity_curve_takes_the_period(flows: Flows) -> None:
    flows.cycles.platform.now = at("23:00")

    equity = flows.read(
        "read_flow_equity",
        {"flow_id": flows.flow_id, "period": "range", "since": "2026-11-11T00:00Z", "until": "2026-11-11T01:00Z"},
    )

    assert equity["points"] == []

"""R1.5.7: the tools of the MCP server take the execution of a flow and its wait, and the state of the flow they read
lists its orders still waiting, reached by the client of the SDK over Streamable HTTP on the use cases of the API built
with the fake adapters (ADR esecuzione-a-limite-nella-dashboard).
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

import pytest
from pytest_bdd import scenarios, then, when

from autotrading.domain.orders.direction import Direction
from autotrading.domain.orders.flow_link import FlowLink
from autotrading.domain.orders.limit_order import LimitOrder
from autotrading.domain.orders.order import OrderOrigin, OrderSource
from autotrading.domain.orders.waiting_order import WaitingOrder
from tests.support.flow_cycles import FlowCycles, at
from tests.support.flows import OPENROUTER_MODEL
from tests.support.mcp_session import McpSession, body_of

scenarios(
    "E1-flussi-autonomi/F1.5-rischio-ed-esecuzione/R1.5.7-esecuzione-a-limite-nella-dashboard/mcp/R1.5.7-esecuzione-a-limite-nella-dashboard.feature"
)

USER = "anna"
AT_CREATION = {"mode": "limit", "limit_wait_minutes": 5}
AT_MODIFICATION = {"mode": "limit", "limit_wait_minutes": 10}


def given_parts(execution: Mapping[str, object]) -> dict[str, object]:
    """The parts of the execution a client gives; the answer adds the default wait, which no client gives."""
    return {name: execution[name] for name in AT_CREATION}


@dataclass
class Session:
    """The flow "alfa" of anna with an opening of BTC still waiting, the MCP server in front of the platform and what
    the client got from each tool."""

    cycles: FlowCycles = field(default_factory=FlowCycles)
    answers: dict[str, dict[str, Any]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.alfa = self.cycles.add_flow(USER, "alfa", assets=("BTC",))
        self.mcp = McpSession(self.cycles.platform)
        source = OrderSource(OrderOrigin.FLOW, flow=FlowLink(self.alfa.id.value, at("10:00"), "BTC"))
        order = LimitOrder("BTC", Direction.LONG, Decimal("0.002"), Decimal(90000))
        waiting = WaitingOrder(
            self.alfa.assigned_account_id, source, 2, order, at("14:00"), filled_size=Decimal("0.001")
        )
        self.cycles.platform.waiting_orders.orders.append((self.alfa.tenant_id, waiting))

    def call(self, tool: str, arguments: dict[str, object]) -> dict[str, Any]:
        result = self.mcp.call_as(USER, tool, arguments)
        assert not result.is_error, body_of(result)
        self.answers[tool] = body_of(result)
        return self.answers[tool]


@pytest.fixture
def session() -> Session:
    return Session()


@when("un client MCP crea o modifica un flusso")
def client_creates_and_modifies(session: Session) -> None:
    creation = {
        "account_id": str(session.alfa.assigned_account_id),
        "allocated_capital": "50",
        "name": "nuovo",
        "assets": ["SOL"],
        "model": OPENROUTER_MODEL,
        "max_leverage": 3,
        "max_margin_exposure_percent": "10",
        "execution": AT_CREATION,
    }
    session.call("create_flow", {"flow": creation})
    modification: dict[str, object] = {
        "flow_id": str(session.alfa.id.value),
        "modification": {"execution": AT_MODIFICATION},
    }
    session.call("modify_flow", modification)


@then("può indicare l'esecuzione e il tempo di attesa")
def execution_and_wait_taken(session: Session) -> None:
    created = session.answers["create_flow"]
    read = session.call("get_flow", {"flow_id": created["id"]})

    assert (given_parts(created["execution"]), given_parts(read["execution"])) == (AT_CREATION, AT_CREATION)
    assert given_parts(session.answers["modify_flow"]["execution"]) == AT_MODIFICATION
    assert session.cycles.flow("alfa").configuration.limit_wait_minutes == AT_MODIFICATION["limit_wait_minutes"]


@then("lo stato del flusso letto via MCP elenca gli ordini in attesa")
def state_lists_the_waiting_orders(session: Session) -> None:
    state = session.call("read_flow_state", {"flow_id": str(session.alfa.id.value)})

    assert state["waiting_orders"] == [
        {
            "asset": "BTC",
            "side": "acquisto",
            "kind": "apertura",
            "price": "90000",
            "size": "0.002",
            "filled_size": "0.001",
            "expires_at": "2026-11-12T14:00:00Z",
        }
    ]

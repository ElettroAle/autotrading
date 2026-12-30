"""R5.5.10: a flow without a default stop loss, run by the worker and chosen from the MCP tools (ADR
stop-loss-predefinito-disattivabile).
"""

from dataclasses import dataclass, field

import pytest
from pytest_bdd import then, when

from tests.support.mcp_session import McpSession, body_of
from tests.support.steps import quoted
from tests.support.steps_mcp_access import *  # noqa: F403 - the call without access
from tests.support.steps_r3_1_2 import *  # noqa: F403 - the openings and the protections of R3.1.2
from tests.support.steps_r3_1_2 import Protection


@dataclass
class McpChoice:
    """What the MCP client asked and read back."""

    protection: Protection
    detail: dict[str, object] = field(default_factory=dict)


@pytest.fixture
def choice(protection: Protection) -> McpChoice:
    return McpChoice(protection)


@then(quoted('sull\'exchange non c\'è un ordine di stop loss per "{flow}" su "{asset}"'))
def no_stop(protection: Protection, flow: str, asset: str) -> None:
    assert protection.protections(flow, asset) == ()


@when(quoted('"{flow}" esegue un altro ciclo'))
def another_cycle(protection: Protection, flow: str) -> None:
    protection.flow_cycles.run(flow, "10:15")


@when(quoted('il client MCP di "{user}" spegne lo stop predefinito di "{flow}"'))
def mcp_disables(choice: McpChoice, user: str, flow: str) -> None:
    flow_cycles = choice.protection.flow_cycles
    flow_cycles.add_flow(user, flow, assets=("BTC",))
    flow_id = str(flow_cycles.flow(flow).id.value)
    session = McpSession(flow_cycles.platform)
    modification = {"default_stop_loss_percent": 0}
    result = session.call_as(user, "modify_flow", {"flow_id": flow_id, "modification": modification})
    assert not result.is_error, result.content
    choice.detail = body_of(session.call_as(user, "get_flow", {"flow_id": flow_id}))


@then(quoted('il dettaglio di "{flow}" letto dagli strumenti riporta lo stop predefinito 0'))
def detail_reports_it(choice: McpChoice, flow: str) -> None:
    assert choice.detail["id"] == str(choice.protection.flow_cycles.flow(flow).id.value)
    assert choice.detail["default_stop_loss_percent"] == "0"

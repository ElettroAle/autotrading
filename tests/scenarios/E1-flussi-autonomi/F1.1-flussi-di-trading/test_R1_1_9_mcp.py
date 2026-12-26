"""R1.1.9: the tools of the MCP server set the start time of a flow as a new version of its configuration and read it
back, reached by the client of the SDK over Streamable HTTP on the use cases of the API built with the fake adapters
(ADR orario-fisso-dei-cicli-sulla-griglia-dall-epoca).
"""

from dataclasses import dataclass, field
from typing import Any

import pytest
from pytest_bdd import parsers, scenarios, then, when

from autotrading.domain.flows.cycle_start_time import CycleStartTime
from autotrading.domain.flows.flow import Flow
from tests.support.flow_cycles import FlowCycles
from tests.support.mcp_session import McpSession, body_of

scenarios(
    "E1-flussi-autonomi/F1.1-flussi-di-trading/R1.1.9-orario-fisso-dei-cicli/mcp/R1.1.9-orario-fisso-dei-cicli.feature"
)


@dataclass
class Session:
    """The flows of the scenario, the MCP server in front of the platform and the flow as it was before the tools."""

    cycles: FlowCycles = field(default_factory=FlowCycles)
    before: dict[str, Flow] = field(default_factory=dict)
    user: str = ""

    def __post_init__(self) -> None:
        self.mcp = McpSession(self.cycles.platform)

    def call(self, user: str, tool: str, arguments: dict[str, object]) -> dict[str, Any]:
        result = self.mcp.call_as(user, tool, arguments)
        assert not result.is_error, body_of(result)
        return body_of(result)


@pytest.fixture
def session() -> Session:
    return Session()


@when(
    parsers.re(
        r'^"(?P<user>[^"]+)" imposta con gli strumenti MCP l\'orario di partenza (?P<time>\d\d:\d\d) UTC su '
        r'"(?P<flow>[^"]+)"$'
    )
)
def set_start_time(session: Session, user: str, time: str, flow: str) -> None:
    session.user = user
    session.before[flow] = session.cycles.add_flow(user, flow, assets=("BTC",))
    modification: dict[str, object] = {
        "flow_id": str(session.before[flow].id.value),
        "modification": {"cycle_start_time": time},
    }
    session.call(user, "modify_flow", modification)


@then(
    parsers.re(r'^"(?P<flow>[^"]+)" ha una versione nuova della configurazione con l\'orario (?P<time>\d\d:\d\d) UTC$')
)
def new_version_with_start_time(session: Session, flow: str, time: str) -> None:
    before = session.before[flow]
    read = session.call(session.user, "get_flow", {"flow_id": str(before.id.value)})

    assert (read["version"], read["cycle_start_time"]) == (before.configuration.version + 1, time)
    assert session.cycles.flow(flow).configuration.cycle_start_time == CycleStartTime.parsed(time)

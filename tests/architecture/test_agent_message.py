"""ADR-messaggio-di-un-agente-come-tipo-di-evento-del-conto: the message of an agent is a type of event of the account
with an icon of its own; its limits are rules of the domain; its hourly maximum is a setting read only by the
configuration of the API; no route of the API sends it.

ADR-strumento-mcp-per-la-notifica-di-un-agente: the MCP server tells the user with `send_notification`, declared in its
own module of the adapter on the use case of the message of an agent, the only tool besides the readings and operations
on the flows.
"""

import ast
from pathlib import Path

import pytest

from autotrading.application.notifications import send_agent_message
from autotrading.domain.notifications.notification_event import NotificationEvent
from tests.support.architecture import SOURCE_ROOT
from tests.support.mcp_session import McpSession
from tests.support.platform import Platform

SETTING = "AGENT_MESSAGES_PER_HOUR"
SETTING_READER = "adapters/inbound/api/configuration.py"
API_FOLDER = "adapters/inbound/api"
# The composition of the use cases of the tenant builds it for the MCP server: no route calls it.
COMPOSITION_OF_THE_TENANT = "adapters/inbound/api/tenant_use_cases.py"
USE_CASE = "send_agent_message"
TOOL = "send_notification"
TOOL_MODULE = "adapters/inbound/mcp/notification_tools.py"
LIMIT_ERRORS = {"AgentMessageTitleOutOfLimitsError", "AgentMessageTextOutOfLimitsError"}

READS_THE_SETTING = 'MAXIMUM = source.optional("AGENT_MESSAGES_PER_HOUR")\n'
READS_ANOTHER_SETTING = 'SLIPPAGE = source.optional("ORDER_MAX_SLIPPAGE_PERCENT")\n'
A_ROUTE_THAT_SENDS = """
@router.post("/agent-messages")
def send(body, use_cases):
    return use_cases.send_agent_message.execute(body.command())
"""
A_ROUTE_THAT_READS = """
@router.get("/notifications")
def notifications(use_cases):
    return use_cases.list_inbox_notifications.execute(None)
"""


def _sources() -> dict[str, str]:
    return {
        path.relative_to(SOURCE_ROOT).as_posix(): path.read_text(encoding="utf-8")
        for path in Path(SOURCE_ROOT).rglob("*.py")
    }


def setting_readers(sources: dict[str, str]) -> list[str]:
    """The modules that name the hourly maximum of the installation."""
    return sorted(path for path, text in sources.items() if f'"{SETTING}"' in text)


def routes_that_send(sources: dict[str, str]) -> list[str]:
    """The modules of the API, besides the composition of the tenant, that call the use case of the message."""
    return sorted(
        path
        for path, text in sources.items()
        if path.startswith(f"{API_FOLDER}/") and path != COMPOSITION_OF_THE_TENANT and USE_CASE in text
    )


def modules_declaring_the_tool(sources: dict[str, str]) -> list[str]:
    return sorted(
        path
        for path, text in sources.items()
        for node in ast.walk(ast.parse(text))
        if isinstance(node, ast.FunctionDef) and node.name == TOOL
    )


def test_adr_messaggio_di_un_agente_is_an_event_of_the_account_with_an_icon_of_its_own() -> None:
    event = NotificationEvent.AGENT_MESSAGE

    assert not event.of_flow
    assert [other for other in NotificationEvent if other is not event and other.icon == event.icon] == []


def test_adr_messaggio_di_un_agente_the_hourly_maximum_is_read_only_by_the_configuration_of_the_api() -> None:
    assert setting_readers(_sources()) == [SETTING_READER]


def test_adr_messaggio_di_un_agente_a_module_reading_the_setting_is_found() -> None:
    assert setting_readers({"adapters/inbound/mcp/server.py": READS_THE_SETTING}) == ["adapters/inbound/mcp/server.py"]
    assert setting_readers({"adapters/inbound/mcp/server.py": READS_ANOTHER_SETTING}) == []


def test_adr_messaggio_di_un_agente_no_route_of_the_api_sends_the_message() -> None:
    assert routes_that_send(_sources()) == []


@pytest.mark.parametrize(
    ("sources", "found"),
    [
        ({"adapters/inbound/api/agent_messages.py": A_ROUTE_THAT_SENDS}, ["adapters/inbound/api/agent_messages.py"]),
        ({"adapters/inbound/api/notification_inbox.py": A_ROUTE_THAT_READS}, []),
        ({COMPOSITION_OF_THE_TENANT: A_ROUTE_THAT_SENDS}, []),
    ],
)
def test_adr_messaggio_di_un_agente_a_route_that_sends_is_found(sources: dict[str, str], found: list[str]) -> None:
    assert routes_that_send(sources) == found


def test_adr_messaggio_di_un_agente_the_use_case_builds_the_message_of_the_domain_with_its_limits() -> None:
    tree = ast.parse(Path(send_agent_message.__file__).read_text(encoding="utf-8"))
    built = {node.func.id for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
    raised = {
        node.exc.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call) and isinstance(node.exc.func, ast.Name)
    }

    assert "AgentMessage" in built
    assert raised.isdisjoint(LIMIT_ERRORS)


def test_adr_strumento_mcp_the_tool_is_declared_in_its_own_module() -> None:
    assert modules_declaring_the_tool(_sources()) == [TOOL_MODULE]


def test_adr_strumento_mcp_a_tool_declared_among_the_operations_on_the_flows_is_found() -> None:
    declared = f"def install(server):\n    @server.tool()\n    def {TOOL}(title, text):\n        return None\n"
    sources = {"adapters/inbound/mcp/operation_tools.py": declared}

    assert modules_declaring_the_tool(sources) == ["adapters/inbound/mcp/operation_tools.py"]


def test_adr_strumento_mcp_the_server_lists_the_tool_with_title_and_text() -> None:
    [tool] = [tool for tool in McpSession(Platform()).tools_as("anna") if tool.name == TOOL]

    assert set(tool.input_schema["properties"]) == {"title", "text"}

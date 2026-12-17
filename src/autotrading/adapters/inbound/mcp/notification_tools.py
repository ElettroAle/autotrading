"""The tool an agent tells the user with: the only one besides the readings and operations on the flows (ADR
strumento-mcp-per-la-notifica-di-un-agente)."""

from collections.abc import Callable
from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, ToolAnnotations

from autotrading.adapters.inbound.mcp.notification_views import NotificationSentView
from autotrading.adapters.inbound.mcp.tool_results import answer_of
from autotrading.adapters.inbound.mcp.use_cases import McpUseCases
from autotrading.application.notifications.send_agent_message import SendAgentMessageCommand

# Every call notifies once more: two calls are two notifications.
NOTIFYING = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False)


def install_notification_tools(server: MCPServer, use_cases: Callable[[], McpUseCases]) -> None:
    @server.tool(
        description=(
            "Manda all'utente una notifica sui canali che ha scelto per i messaggi di un agente: titolo da 1 a 100 "
            "caratteri e testo semplice da 1 a 3000, entro il massimo orario dell'installazione. Risponde con i canali "
            "su cui è accodata; senza canali la notifica resta nella campanella della dashboard."
        ),
        annotations=NOTIFYING,
    )
    def send_notification(title: str, text: str) -> Annotated[CallToolResult, NotificationSentView]:
        command = SendAgentMessageCommand(title, text)
        return answer_of(lambda: NotificationSentView.of(use_cases().send_agent_message.execute(command)))

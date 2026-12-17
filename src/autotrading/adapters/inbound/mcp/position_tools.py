"""The tool an agent closes a position with: the manual closing of the API, the only order a tool commands by hand
(ADR strumenti-mcp-per-conti-operazioni-fonti-e-chiusura)."""

from collections.abc import Callable
from typing import Annotated
from uuid import UUID

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, ToolAnnotations

from autotrading.adapters.inbound.mcp.position_views import OrderOutcomeView
from autotrading.adapters.inbound.mcp.tool_results import answer_of
from autotrading.adapters.inbound.mcp.use_cases import McpUseCases
from autotrading.application.orders.close_position import ClosePositionCommand
from autotrading.domain.tenancy.user_id import UserId

# Every call sends one more order that takes a position away: a second one finds nothing to close.
CLOSING = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=False)


def install_position_tools(
    server: MCPServer, use_cases: Callable[[], McpUseCases], user_of_request: Callable[[], UserId]
) -> None:
    @server.tool(
        description=(
            "Chiude a mercato la posizione aperta dell'asset su un conto dell'utente, come il comando di chiusura "
            "della dashboard. Risponde con l'esito dell'ordine: ciò che l'exchange ha eseguito, o il motivo del "
            "rifiuto. Ciò che è eseguito entra nella storia del flusso che tratta l'asset."
        ),
        annotations=CLOSING,
    )
    def close_position(account_id: UUID, coin: str) -> Annotated[CallToolResult, OrderOutcomeView]:
        def close() -> OrderOutcomeView:
            # The outcome is the answer, even when the exchange refuses the order (R0.3.3, ADR 0023).
            command = ClosePositionCommand(account_id, coin, user_of_request())
            return OrderOutcomeView.of(use_cases().close_position.execute(command))

        return answer_of(close)

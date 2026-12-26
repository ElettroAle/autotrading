"""The tool an agent closes a position with: the manual closing of the API, the only order a tool commands by hand
(ADR strumenti-mcp-per-conti-operazioni-fonti-e-chiusura)."""

from collections.abc import Callable
from uuid import UUID

from fastmcp import FastMCP
from mcp.types import CallToolResult, ToolAnnotations

from autotrading.adapters.inbound.mcp.position_views import OrderOutcomeView
from autotrading.adapters.inbound.mcp.tool_results import answer_of, output_of
from autotrading.adapters.inbound.mcp.use_cases import McpUseCases
from autotrading.application.orders.close_position import ClosePositionCommand
from autotrading.domain.tenancy.user_id import UserId

# Every call sends one more order that takes a position away: a second one finds nothing to close.
CLOSING = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=False)


def install_position_tools(
    server: FastMCP[object], use_cases: Callable[[], McpUseCases], user_of_request: Callable[[], UserId]
) -> None:
    @server.tool(
        description=(
            "Chiude a mercato la posizione aperta dell'asset su un conto dell'utente, come il comando di chiusura "
            "dell'API: tutta, o la percentuale indicata da 1 a 100. Risponde con l'esito dell'ordine: ciò che "
            "l'exchange ha eseguito, o il motivo del rifiuto, e whole_position dice se la posizione è chiusa "
            "tutta, anche quando lo diventa perché il resto sarebbe sotto il minimo dell'exchange. La chiusura di "
            "tutta la posizione entra nella storia del flusso che tratta l'asset."
        ),
        annotations=CLOSING,
        output_schema=output_of(OrderOutcomeView),
    )
    def close_position(account_id: UUID, coin: str, percent: int | None = None) -> CallToolResult:
        def close() -> OrderOutcomeView:
            # The outcome is the answer, even when the exchange refuses the order (R0.3.3, ADR 0023); a percentage
            # closes that part of the position, none the whole of it (R5.4.1).
            command = ClosePositionCommand(account_id, coin, user_of_request(), percent)
            return OrderOutcomeView.of(use_cases().close_position.execute(command))

        return answer_of(close)

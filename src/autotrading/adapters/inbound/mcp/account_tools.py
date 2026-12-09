"""The tool an agent opens a simulated account with: the registration of the API, never with credentials (ADR
strumento-mcp-per-il-conto-simulato)."""

from collections.abc import Callable
from decimal import Decimal
from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, ToolAnnotations

from autotrading.adapters.inbound.mcp.account_views import SimulatedAccountView
from autotrading.adapters.inbound.mcp.tool_results import answer_of
from autotrading.adapters.inbound.mcp.use_cases import McpUseCases
from autotrading.application.accounts.register_account import RegisterAccountCommand

# Every call opens one more account: the second with the same name is refused.
CREATING = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False)


def install_account_tools(server: MCPServer, use_cases: Callable[[], McpUseCases]) -> None:
    @server.tool(
        description=(
            "Crea un conto simulato dell'utente su un exchange a saldo virtuale, col saldo di partenza dato, maggiore "
            "di zero; il nome dell'exchange è quello che mostra list_accounts. Risponde con il conto creato, il saldo "
            "e la sua valuta. Un exchange che muove fondi veri o di prova è rifiutato."
        ),
        annotations=CREATING,
    )
    def create_simulated_account(
        name: str, exchange: str, virtual_balance: Decimal
    ) -> Annotated[CallToolResult, SimulatedAccountView]:
        # No credentials and no expiry, whatever the caller sends: the tool has no field for them.
        command = RegisterAccountCommand(name, exchange, {}, None, virtual_balance)
        return answer_of(lambda: SimulatedAccountView.of(use_cases().register_account.execute(command)))

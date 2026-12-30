"""The tools an agent works on the accounts with: the registration of a simulated account, never with credentials (ADR
strumento-mcp-per-il-conto-simulato), and the margin mode of an account (R6.3.6, ADR
margine-isolato-o-in-comune-scelto-per-conto)."""

from collections.abc import Callable
from decimal import Decimal
from uuid import UUID

from fastmcp import FastMCP
from mcp.types import CallToolResult, ToolAnnotations

from autotrading.adapters.inbound.mcp.account_views import AccountMarginView, SimulatedAccountView
from autotrading.adapters.inbound.mcp.tool_results import answer_of, output_of
from autotrading.adapters.inbound.mcp.use_cases import McpUseCases
from autotrading.application.accounts.register_account import RegisterAccountCommand
from autotrading.application.accounts.set_margin_mode import SetMarginModeCommand
from autotrading.domain.accounts.account_id import AccountId
from autotrading.domain.margin_mode import MarginMode

# Every call opens one more account: the second with the same name is refused.
CREATING = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False)
# Choosing again the margin an account has changes nothing.
CHOOSING = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True)


def install_account_tools(server: FastMCP[object], use_cases: Callable[[], McpUseCases]) -> None:
    @server.tool(
        description=(
            "Crea un conto simulato dell'utente su un exchange a saldo virtuale, col saldo di partenza dato, maggiore "
            "di zero; il nome dell'exchange è quello che mostra list_accounts. Risponde con il conto creato, il saldo "
            "e la sua valuta. Un exchange che muove fondi veri o di prova è rifiutato."
        ),
        annotations=CREATING,
        output_schema=output_of(SimulatedAccountView),
    )
    def create_simulated_account(name: str, exchange: str, virtual_balance: Decimal) -> CallToolResult:
        # No credentials and no expiry, whatever the caller sends: the tool has no field for them.
        command = RegisterAccountCommand(name, exchange, {}, None, virtual_balance)
        return answer_of(lambda: SimulatedAccountView.of(use_cases().register_account.execute(command)))

    @server.tool(
        description=(
            "Sceglie il margine di un conto dell'utente: isolated, ogni posizione garantita dal proprio margine, "
            "oppure cross, tutte le posizioni del conto garantite in comune dal suo saldo, anche quelle di flussi "
            "diversi. Si cambia solo senza posizioni aperte né ordini in attesa sul conto."
        ),
        annotations=CHOOSING,
        output_schema=output_of(AccountMarginView),
    )
    def set_account_margin_mode(account_id: UUID, margin_mode: MarginMode) -> CallToolResult:
        def choose() -> AccountMarginView:
            use_cases().set_margin_mode.execute(SetMarginModeCommand(AccountId(account_id), margin_mode))
            return AccountMarginView(str(account_id), margin_mode.value)

        return answer_of(choose)

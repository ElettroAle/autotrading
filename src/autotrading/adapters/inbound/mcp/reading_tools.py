"""The tools that read the data of the user: one for each reading of the API, on the same use case and command."""

from collections.abc import Callable
from datetime import datetime
from uuid import UUID

from fastmcp import FastMCP
from mcp.types import CallToolResult, ToolAnnotations

from autotrading.adapters.inbound.mcp.account_state_views import AccountStateView
from autotrading.adapters.inbound.mcp.account_total_views import AccountTotalView
from autotrading.adapters.inbound.mcp.equity_views import FlowEquityView
from autotrading.adapters.inbound.mcp.flow_views import FlowView
from autotrading.adapters.inbound.mcp.operations_page_views import OperationsPageView
from autotrading.adapters.inbound.mcp.reading_filters import (
    ClosedPositionFilters,
    CycleFilters,
    OperationFilters,
    UniverseParameters,
)
from autotrading.adapters.inbound.mcp.reading_views import (
    AccountListView,
    AccountView,
    ClosedPositionPageView,
    CycleDetailView,
    CyclePageView,
    FlowListView,
    FlowOverviewView,
    FlowRankingView,
    FlowStateView,
    FlowStatisticsView,
    RankingView,
)
from autotrading.adapters.inbound.mcp.source_views import SourceListView, SourceView
from autotrading.adapters.inbound.mcp.tool_results import answer_of, output_of
from autotrading.adapters.inbound.mcp.universe_views import FlowUniverseView, UniverseEntryView, UniverseListView
from autotrading.adapters.inbound.mcp.use_cases import McpUseCases
from autotrading.application.accounts.read_account_state import ReadAccountStateCommand
from autotrading.application.flows.get_flow import GetFlowCommand
from autotrading.application.flows.list_closed_positions import ListClosedPositionsCommand
from autotrading.application.flows.list_cycles import ListCyclesCommand
from autotrading.application.flows.list_flow_operations import ListFlowOperationsCommand
from autotrading.application.flows.list_flow_overviews import ListFlowOverviewsCommand
from autotrading.application.flows.operations_cursor import cursor_of
from autotrading.application.flows.rank_flows import RankFlowsCommand
from autotrading.application.flows.read_account_total import ReadAccountTotalCommand
from autotrading.application.flows.read_cycle import ReadCycleCommand
from autotrading.application.flows.read_flow_equity import ReadFlowEquityCommand
from autotrading.application.flows.read_flow_memory import FlowMemoryReading, ReadFlowMemoryCommand
from autotrading.application.flows.read_flow_results import ReadFlowResultsCommand
from autotrading.application.flows.read_flow_statistics import ReadFlowStatisticsCommand
from autotrading.application.flows.read_flow_universe import ReadFlowUniverseCommand
from autotrading.domain.accounts.account_id import AccountId
from autotrading.domain.flows.flow_id import FlowId

READING = ToolAnnotations(read_only_hint=True, open_world_hint=False)
PERIOD_NAMES = "30m, 1h, 6h, 12h, 24h, 7d, 30d, all (predefinito) o range"
PERIOD = f"Periodo: {PERIOD_NAMES}; con range since e until, istanti ISO 8601."


def install_reading_tools(server: FastMCP[object], use_cases: Callable[[], McpUseCases]) -> None:
    _install_flow_readings(server, use_cases)
    _install_equity_readings(server, use_cases)
    _install_universe_readings(server, use_cases)
    _install_account_readings(server, use_cases)
    _install_account_total_readings(server, use_cases)
    _install_source_readings(server, use_cases)


def _install_equity_readings(server: FastMCP[object], use_cases: Callable[[], McpUseCases]) -> None:
    @server.tool(
        description="Equity curve di un flusso nel periodo: i punti dei cicli (cycle vero) e i valori letti fra un "
        f"ciclo e l'altro (cycle falso), al più 1000 salvo i soli cicli oltre quel numero. {PERIOD}",
        annotations=READING,
        output_schema=output_of(FlowEquityView),
    )
    def read_flow_equity(
        flow_id: UUID, period: str = "all", since: datetime | None = None, until: datetime | None = None
    ) -> CallToolResult:
        def read() -> FlowEquityView:
            command = ReadFlowEquityCommand(flow_id, period, since, until, detailed=True)
            return FlowEquityView.of(use_cases().read_flow_equity.execute(command))

        return answer_of(read)


def _install_universe_readings(server: FastMCP[object], use_cases: Callable[[], McpUseCases]) -> None:
    @server.tool(
        description="Universo automatico di un flusso: lista corrente, ultimo e prossimo aggiornamento "
        "(lunedì 00:00 UTC), asset entrati e usciti; parametri nulli per un flusso con la lista degli asset.",
        annotations=READING,
        output_schema=output_of(FlowUniverseView),
    )
    def read_flow_universe(flow_id: UUID) -> CallToolResult:
        return answer_of(
            lambda: FlowUniverseView.of(
                use_cases().read_flow_universe.execute(ReadFlowUniverseCommand(FlowId(flow_id)))
            )
        )

    @server.tool(
        description="Lista di oggi dell'universo automatico su un conto: posto, asset, volume ed età in giorni. Numero "
        "di asset da 1 a 100 (34), giorni di volume da 7 a 90 (30), età minima da 0 a 365 giorni (90); il flusso in "
        "modifica, se dato, tiene i suoi asset.",
        annotations=READING,
        output_schema=output_of(UniverseListView),
    )
    def preview_asset_universe(
        account_id: UUID, parameters: UniverseParameters | None = None, flow_id: UUID | None = None
    ) -> CallToolResult:
        def read() -> UniverseListView:
            command = (parameters or UniverseParameters()).command(account_id, flow_id)
            entries = use_cases().preview_asset_universe.execute(command)
            return UniverseListView([UniverseEntryView.of(entry) for entry in entries])

        return answer_of(read)


def _install_source_readings(server: FastMCP[object], use_cases: Callable[[], McpUseCases]) -> None:
    @server.tool(
        description=(
            "Fonti che un flusso può avere, ciascuna con descrizione, parametri (nome, tipo, predefinito, minimo, "
            "massimo, valori ammessi) e adapter; ogni adapter coi suoi parametri, se offre lo storico, se è "
            "attivabile per l'utente e, quando non lo è, il motivo."
        ),
        annotations=READING,
        output_schema=output_of(SourceListView),
    )
    def list_sources() -> CallToolResult:
        return answer_of(
            lambda: SourceListView([SourceView.of(each) for each in use_cases().list_source_offers.execute()])
        )


def _install_account_readings(server: FastMCP[object], use_cases: Callable[[], McpUseCases]) -> None:
    @server.tool(
        description="Conti dell'utente con il capitale assegnato ai loro flussi.",
        annotations=READING,
        output_schema=output_of(AccountListView),
    )
    def list_accounts() -> CallToolResult:
        return answer_of(
            lambda: AccountListView([AccountView.of(each) for each in use_cases().list_accounts.execute()])
        )

    @server.tool(
        description=(
            "Stato di un conto letto ora dall'exchange: saldo, margine disponibile, posizioni aperte con leva, prezzi, "
            "PnL non realizzato e prezzo di liquidazione, e istante della lettura; per gli asset condivisi fra flussi "
            "anche la posizione complessiva con la quota di ogni flusso."
        ),
        annotations=READING,
        output_schema=output_of(AccountStateView),
    )
    def read_account_state(account_id: UUID) -> CallToolResult:
        command = ReadAccountStateCommand(AccountId(account_id))
        return answer_of(lambda: AccountStateView.of(use_cases().read_account_state.execute(command)))

    @server.tool(
        description=(
            "Esecuzioni e pagamenti di funding di un flusso dalla più recente, al più 50 per pagina, con i totali "
            "dell'intero filtro; filtri facoltativi per asset e periodo. next è il riferimento della pagina "
            "successiva, da ridare in after; nullo sull'ultima."
        ),
        annotations=READING,
        output_schema=output_of(OperationsPageView),
    )
    def list_flow_operations(
        flow_id: UUID, filters: OperationFilters | None = None, after: str | None = None
    ) -> CallToolResult:
        def read() -> OperationsPageView:
            query = (filters or OperationFilters()).query(None if after is None else cursor_of(after))
            return OperationsPageView.of(
                use_cases().list_flow_operations.execute(ListFlowOperationsCommand(flow_id, query))
            )

        return answer_of(read)


def _install_account_total_readings(server: FastMCP[object], use_cases: Callable[[], McpUseCases]) -> None:
    @server.tool(
        description="Vista complessiva di un conto, la somma dei suoi flussi né in bozza né archiviati: valore, "
        "guadagno nel periodo e in percentuale sul capitale dei flussi, linea del valore, ogni flusso col suo peso e "
        f"posizioni per asset, al rialzo e al ribasso, con le quote di ogni flusso. {PERIOD}",
        annotations=READING,
        output_schema=output_of(AccountTotalView),
    )
    def read_account_total(
        account_id: UUID, period: str = "all", since: datetime | None = None, until: datetime | None = None
    ) -> CallToolResult:
        def read() -> AccountTotalView:
            command = ReadAccountTotalCommand(account_id, period, since, until)
            return AccountTotalView.of(use_cases().read_account_total.execute(command))

        return answer_of(read)


def _install_flow_readings(server: FastMCP[object], use_cases: Callable[[], McpUseCases]) -> None:
    @server.tool(
        description=f"Elenco dei flussi in uso con stato, valore, PnL dall'avvio e ultimi cicli. {PERIOD}",
        annotations=READING,
        output_schema=output_of(FlowListView),
    )
    def list_flows(period: str = "all", since: datetime | None = None, until: datetime | None = None) -> CallToolResult:
        def read() -> FlowListView:
            overviews = use_cases().list_flow_overviews.execute(ListFlowOverviewsCommand(period, since, until))
            return FlowListView([FlowOverviewView.of(each) for each in overviews])

        return answer_of(read)

    @server.tool(
        description="Dettaglio di un flusso con la versione della configurazione in vigore.",
        annotations=READING,
        output_schema=output_of(FlowView),
    )
    def get_flow(flow_id: UUID) -> CallToolResult:
        return answer_of(lambda: FlowView.of(use_cases().get_flow.execute(GetFlowCommand(FlowId(flow_id)))))

    @server.tool(
        description=f"Stato di un flusso letto ora: capitale, liquidità, posizioni aperte e risultati. {PERIOD}",
        annotations=READING,
        output_schema=output_of(FlowStateView),
    )
    def read_flow_state(
        flow_id: UUID, period: str = "all", since: datetime | None = None, until: datetime | None = None
    ) -> CallToolResult:
        def read() -> FlowStateView:
            command = ReadFlowResultsCommand(flow_id, period, since, until)
            return FlowStateView.of(use_cases().read_flow_results.execute(command))

        return answer_of(read)

    @server.tool(
        description="Posizioni chiuse di un flusso, dalla chiusura più recente, a pagine, con filtri facoltativi.",
        annotations=READING,
        output_schema=output_of(ClosedPositionPageView),
    )
    def list_closed_positions(
        flow_id: UUID, page: int = 1, filters: ClosedPositionFilters | None = None
    ) -> CallToolResult:
        def read() -> ClosedPositionPageView:
            criteria = (filters or ClosedPositionFilters()).criteria()
            command = ListClosedPositionsCommand(flow_id, page, criteria)
            return ClosedPositionPageView.of(use_cases().list_closed_positions.execute(command))

        return answer_of(read)

    @server.tool(
        description="Cicli di un flusso con esito e decisioni, dal più recente, a pagine, con filtri facoltativi.",
        annotations=READING,
        output_schema=output_of(CyclePageView),
    )
    def list_cycles(flow_id: UUID, page: int = 1, filters: CycleFilters | None = None) -> CallToolResult:
        def read() -> CyclePageView:
            command = ListCyclesCommand(flow_id, page, (filters or CycleFilters()).criteria())
            return CyclePageView.of(use_cases().list_cycles.execute(command))

        return answer_of(read)

    @server.tool(
        description="Un ciclo di un flusso con tutto ciò che ha registrato, decisioni dell'agente comprese.",
        annotations=READING,
        output_schema=output_of(CycleDetailView),
    )
    def read_cycle(flow_id: UUID, planned_at: datetime) -> CallToolResult:
        return answer_of(
            lambda: CycleDetailView.of(use_cases().read_cycle.execute(ReadCycleCommand(flow_id, planned_at)))
        )

    @server.tool(
        description="Memoria del flusso: le decisioni precedenti per asset, con motivo, invalidazione ed esito, come "
        "l'agente le riceverebbe se il ciclo partisse ora; vuota se la memoria non è attiva.",
        annotations=READING,
        output_schema=output_of(FlowMemoryReading),
    )
    def read_flow_memory(flow_id: UUID) -> CallToolResult:
        return answer_of(lambda: use_cases().read_flow_memory.execute(ReadFlowMemoryCommand(FlowId(flow_id))))

    @server.tool(
        description=f"Statistiche di un flusso nel periodo. {PERIOD}",
        annotations=READING,
        output_schema=output_of(FlowStatisticsView),
    )
    def read_flow_statistics(
        flow_id: UUID, period: str = "all", since: datetime | None = None, until: datetime | None = None
    ) -> CallToolResult:
        def read() -> FlowStatisticsView:
            command = ReadFlowStatisticsCommand(flow_id, period, since, until)
            return FlowStatisticsView.of(use_cases().read_flow_statistics.execute(command))

        return answer_of(read)

    @server.tool(
        description=(
            f"Classifica dei flussi nel periodo; con include_trials anche le prove sullo storico concluse, marcate "
            f"con kind trial. {PERIOD}"
        ),
        annotations=READING,
        output_schema=output_of(RankingView),
    )
    def rank_flows(
        period: str = "all",
        since: datetime | None = None,
        until: datetime | None = None,
        include_trials: bool = False,
    ) -> CallToolResult:
        def read() -> RankingView:
            rankings = use_cases().rank_flows.execute(RankFlowsCommand(period, since, until, include_trials))
            return RankingView([FlowRankingView.of(each) for each in rankings])

        return answer_of(read)

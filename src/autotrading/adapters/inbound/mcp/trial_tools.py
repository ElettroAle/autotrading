"""The tools of the trials of the flows on the past: the same use cases and checks of the API (R4.2.1, ADR
coda-delle-prove-nel-worker)."""

from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from fastmcp import FastMCP
from mcp.types import CallToolResult, ToolAnnotations

from autotrading.adapters.inbound.mcp.reading_tools import PERIOD_NAMES
from autotrading.adapters.inbound.mcp.tool_results import answer_of, output_of
from autotrading.adapters.inbound.mcp.trial_views import (
    ListedTrialView,
    ModelCutoffView,
    TrialCyclesView,
    TrialCycleView,
    TrialDeletedView,
    TrialDetailView,
    TrialEstimateView,
    TrialListView,
    TrialSummaryView,
)
from autotrading.adapters.inbound.mcp.use_cases import McpUseCases
from autotrading.application.flows.list_trial_cycles import ListTrialCyclesCommand
from autotrading.application.flows.plan_trial import PlanTrialCommand
from autotrading.application.flows.read_trial import ReadTrialCommand
from autotrading.application.flows.request_trial import RequestTrialCommand
from autotrading.application.flows.set_model_cutoff import SetModelCutoffCommand
from autotrading.domain.flows.trial import TrialChanges

READING = ToolAnnotations(read_only_hint=True, open_world_hint=False)
STARTING = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False)
ENDING = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=False, open_world_hint=False)
PERIOD = (
    "Periodo passato da since (compreso) a until (escluso), istanti ISO 8601 con fuso, al più 180 giorni; il flusso "
    "deve avere un intervallo di almeno 60 minuti. Facoltativi: capital (capitale virtuale, predefinito quello del "
    "flusso), slippage_percent (predefinito 0.1) e, solo per la prova, assets; per una strategia classica "
    "classic_strategy, parameters e preset; per un flusso che decide con un modello IA model e instructions."
)


def install_trial_tools(server: FastMCP[object], use_cases: Callable[[], McpUseCases]) -> None:
    @server.tool(
        description=(
            "Stima una prova sullo storico di un flusso o di una bozza, senza avviarla: cicli, chiamate al modello, "
            f"costo atteso e avviso sul cutoff del modello. {PERIOD}"
        ),
        annotations=READING,
        output_schema=output_of(TrialEstimateView),
    )
    def estimate_flow_trial(  # noqa: PLR0913, PLR0917 - one argument per field of the request
        flow_id: UUID,
        since: datetime,
        until: datetime,
        capital: Decimal | None = None,
        slippage_percent: Decimal | None = None,
        classic_strategy: str | None = None,
        parameters: dict[str, str | None] | None = None,
        preset: str | None = None,
        assets: list[str] | None = None,
        model: str | None = None,
        instructions: str | None = None,
    ) -> CallToolResult:
        command = _plan(
            flow_id,
            since,
            until,
            capital,
            slippage_percent,
            classic_strategy,
            parameters,
            preset,
            assets,
            model,
            instructions,
        )
        return answer_of(lambda: TrialEstimateView.of(use_cases().estimate_trial.execute(command)))

    @server.tool(
        description=(
            f"Avvia una prova sullo storico: parte solo con confirmed vero, dopo la stima; non usa conti né capitale "
            f"vero. Risponde con la prova in coda. {PERIOD}"
        ),
        annotations=STARTING,
        output_schema=output_of(TrialSummaryView),
    )
    def start_flow_trial(  # noqa: PLR0913, PLR0917 - one argument per field of the request
        flow_id: UUID,
        since: datetime,
        until: datetime,
        confirmed: bool = False,
        capital: Decimal | None = None,
        slippage_percent: Decimal | None = None,
        classic_strategy: str | None = None,
        parameters: dict[str, str | None] | None = None,
        preset: str | None = None,
        assets: list[str] | None = None,
        model: str | None = None,
        instructions: str | None = None,
    ) -> CallToolResult:
        command = _plan(
            flow_id,
            since,
            until,
            capital,
            slippage_percent,
            classic_strategy,
            parameters,
            preset,
            assets,
            model,
            instructions,
        )
        request = RequestTrialCommand(command, confirmed)
        return answer_of(lambda: TrialSummaryView.of(use_cases().request_trial.execute(request)))

    @server.tool(
        description="Le prove sullo storico dell'utente con stato e avanzamento, dall'ultima richiesta.",
        annotations=READING,
        output_schema=output_of(TrialListView),
    )
    def list_trials() -> CallToolResult:
        return answer_of(
            lambda: TrialListView(tuple(ListedTrialView.listing(each) for each in use_cases().list_trials.execute()))
        )

    @server.tool(
        description=(
            "Una prova: stato, avanzamento, equity nel tempo accanto al solo detenere BTC, posizioni chiuse con il "
            f"motivo e statistiche. Periodo dell'equity: {PERIOD_NAMES} con since e until."
        ),
        annotations=READING,
        output_schema=output_of(TrialDetailView),
    )
    def read_trial(
        trial_id: UUID,
        period: str = "all",
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> CallToolResult:
        command = ReadTrialCommand(trial_id, period, since, until)
        return answer_of(lambda: TrialDetailView.of(use_cases().read_trial.execute(command)))

    @server.tool(
        description="I cicli di una prova con le decisioni e i motivi della strategia, 50 per pagina.",
        annotations=READING,
        output_schema=output_of(TrialCyclesView),
    )
    def list_trial_cycles(trial_id: UUID, page: int = 1) -> CallToolResult:
        command = ListTrialCyclesCommand(trial_id, page)
        return answer_of(
            lambda: TrialCyclesView(
                tuple(TrialCycleView.of(each) for each in use_cases().list_trial_cycles.execute(command))
            )
        )

    @server.tool(
        description="Annulla una prova in coda o in esecuzione: i cicli già simulati restano.",
        annotations=ENDING,
        output_schema=output_of(TrialSummaryView),
    )
    def cancel_trial(trial_id: UUID) -> CallToolResult:
        return answer_of(lambda: TrialSummaryView.of(use_cases().cancel_trial.execute(trial_id)))

    @server.tool(
        description=(
            "Indica la data di cutoff dell'addestramento di un modello (AAAA-MM-GG), usata per le prove dei flussi "
            "quando il catalogo non la dichiara; senza cutoff toglie quella indicata."
        ),
        annotations=STARTING,
        output_schema=output_of(ModelCutoffView),
    )
    def set_model_cutoff(model: str, cutoff: date | None = None) -> CallToolResult:
        def declare() -> ModelCutoffView:
            use_cases().set_model_cutoff.execute(SetModelCutoffCommand(model, cutoff))
            return ModelCutoffView(model, cutoff)

        return answer_of(declare)

    @server.tool(
        description="Cancella una prova con i suoi cicli e risultati.",
        annotations=ENDING,
        output_schema=output_of(TrialDeletedView),
    )
    def delete_trial(trial_id: UUID) -> CallToolResult:
        def delete() -> TrialDeletedView:
            use_cases().delete_trial.execute(trial_id)
            return TrialDeletedView(trial_id)

        return answer_of(delete)


def _plan(  # noqa: PLR0913, PLR0917 - one argument per field of the request
    flow_id: UUID,
    since: datetime,
    until: datetime,
    capital: Decimal | None,
    slippage_percent: Decimal | None,
    classic_strategy: str | None,
    parameters: dict[str, str | None] | None,
    preset: str | None,
    assets: list[str] | None,
    model: str | None,
    instructions: str | None,
) -> PlanTrialCommand:
    changes = TrialChanges(
        classic_strategy,
        frozendict(parameters or {}),
        preset,
        None if assets is None else tuple(assets),
        model,
        instructions,
    )
    return PlanTrialCommand(flow_id, since, until, changes, capital, slippage_percent)

from dataclasses import dataclass

from autotrading.application.accounts.list_accounts import ListAccountsUseCase
from autotrading.application.accounts.read_account_state import ReadAccountStateUseCase
from autotrading.application.accounts.register_account import RegisterAccountUseCase
from autotrading.application.accounts.set_margin_mode import SetMarginModeUseCase
from autotrading.application.flows.archive_flow import ArchiveFlowUseCase
from autotrading.application.flows.cancel_trial import CancelTrialUseCase
from autotrading.application.flows.cash_out_profits import CashOutProfitsUseCase
from autotrading.application.flows.change_allocated_capital import ChangeAllocatedCapitalUseCase
from autotrading.application.flows.change_flow_status import ChangeFlowStatusUseCase
from autotrading.application.flows.create_flow import CreateFlowUseCase
from autotrading.application.flows.delete_trial import DeleteTrialUseCase
from autotrading.application.flows.duplicate_flow import DuplicateFlowUseCase
from autotrading.application.flows.estimate_trial import EstimateTrialUseCase
from autotrading.application.flows.get_flow import GetFlowUseCase
from autotrading.application.flows.import_flow_strategy import ImportFlowStrategyUseCase
from autotrading.application.flows.list_closed_positions import ListClosedPositionsUseCase
from autotrading.application.flows.list_cycles import ListCyclesUseCase
from autotrading.application.flows.list_flow_operations import ListFlowOperationsUseCase
from autotrading.application.flows.list_flow_overviews import ListFlowOverviewsUseCase
from autotrading.application.flows.list_trial_cycles import ListTrialCyclesUseCase
from autotrading.application.flows.list_trials import ListTrialsUseCase
from autotrading.application.flows.modify_flow import ModifyFlowUseCase
from autotrading.application.flows.preview_asset_universe import PreviewAssetUniverseUseCase
from autotrading.application.flows.rank_flows import RankFlowsUseCase
from autotrading.application.flows.read_account_total import ReadAccountTotalUseCase
from autotrading.application.flows.read_cycle import ReadCycleUseCase
from autotrading.application.flows.read_flow_equity import ReadFlowEquityUseCase
from autotrading.application.flows.read_flow_memory import ReadFlowMemoryUseCase
from autotrading.application.flows.read_flow_results import ReadFlowResultsUseCase
from autotrading.application.flows.read_flow_statistics import ReadFlowStatisticsUseCase
from autotrading.application.flows.read_flow_universe import ReadFlowUniverseUseCase
from autotrading.application.flows.read_trial import ReadTrialUseCase
from autotrading.application.flows.request_on_demand_cycle import RequestOnDemandCycleUseCase
from autotrading.application.flows.request_trial import RequestTrialUseCase
from autotrading.application.flows.resume_flow_openings import ResumeFlowOpeningsUseCase
from autotrading.application.flows.set_model_cutoff import SetModelCutoffUseCase
from autotrading.application.flows.stop_flow import StopFlowUseCase
from autotrading.application.notifications.send_agent_message import SendAgentMessageUseCase
from autotrading.application.orders.close_position import ClosePositionUseCase
from autotrading.application.sources.list_source_offers import ListSourceOffersUseCase


@dataclass(frozen=True, slots=True)
class McpUseCases:
    """The use cases of one request that the tools call: the same instances the API builds for the tenant of the
    request, so the same rules hold. No use case that reads or changes a credential is here, but the registration of an
    account: its tool gives it no credentials (ADR strumento-mcp-per-il-conto-simulato).
    """

    list_flow_overviews: ListFlowOverviewsUseCase
    get_flow: GetFlowUseCase
    read_flow_results: ReadFlowResultsUseCase
    list_closed_positions: ListClosedPositionsUseCase
    list_cycles: ListCyclesUseCase
    read_cycle: ReadCycleUseCase
    read_flow_memory: ReadFlowMemoryUseCase
    read_flow_statistics: ReadFlowStatisticsUseCase
    rank_flows: RankFlowsUseCase
    list_accounts: ListAccountsUseCase
    create_flow: CreateFlowUseCase
    import_flow_strategy: ImportFlowStrategyUseCase
    duplicate_flow: DuplicateFlowUseCase
    modify_flow: ModifyFlowUseCase
    change_flow_status: ChangeFlowStatusUseCase
    stop_flow: StopFlowUseCase
    archive_flow: ArchiveFlowUseCase
    cash_out_profits: CashOutProfitsUseCase
    change_allocated_capital: ChangeAllocatedCapitalUseCase
    request_on_demand_cycle: RequestOnDemandCycleUseCase
    resume_flow_openings: ResumeFlowOpeningsUseCase
    # The message of an agent to the user, the only one that is no operation on the flows (R6.6.2).
    send_agent_message: SendAgentMessageUseCase
    # The registration of an account, which the tool of the simulated account calls without credentials (R6.6.3).
    register_account: RegisterAccountUseCase
    # The margin mode of an account, chosen as the dashboard chooses it (R6.3.6).
    set_margin_mode: SetMarginModeUseCase
    # The live state of an account, the ledger of a flow, the sources a flow may have and the manual closing of a
    # position, as the dashboard reads and commands them (R6.6.4, ADR
    # strumenti-mcp-per-conti-operazioni-fonti-e-chiusura).
    read_account_state: ReadAccountStateUseCase
    list_flow_operations: ListFlowOperationsUseCase
    list_source_offers: ListSourceOffersUseCase
    close_position: ClosePositionUseCase
    # The universe a flow would have today and the one a flow has, as the API reads them (R7.2.4).
    preview_asset_universe: PreviewAssetUniverseUseCase
    read_flow_universe: ReadFlowUniverseUseCase
    # The equity curve of a flow with its values between the cycles, as the dashboard draws it (R2.2.8).
    read_flow_equity: ReadFlowEquityUseCase
    # The flows of an account together, as the tab of its page reads them (R2.2.9).
    read_account_total: ReadAccountTotalUseCase
    estimate_trial: EstimateTrialUseCase
    request_trial: RequestTrialUseCase
    list_trials: ListTrialsUseCase
    read_trial: ReadTrialUseCase
    list_trial_cycles: ListTrialCyclesUseCase
    cancel_trial: CancelTrialUseCase
    delete_trial: DeleteTrialUseCase
    set_model_cutoff: SetModelCutoffUseCase

from autotrading.application.flows.ports import TrialAccount, TrialExchangePort
from autotrading.application.flows.read_cycle_flow import ReadCycleFlowCommand
from autotrading.application.flows.trial_world import TrialFlow, TrialWorld
from autotrading.domain.flows.cycle_account import CycleAccount, CyclePosition
from autotrading.domain.flows.cycle_flow import CycleFlow
from autotrading.domain.flows.flow_state import FlowState
from autotrading.domain.flows.reopening_block import ReopeningBlock

# The name the flow of a trial gives its account and its exchange: none of the platform.
TRIAL_EXCHANGE = "prova"


class ReadTrialCycleFlowUseCase:
    """The flow as a cycle of the trial reads it: the same the real cycle reads, on the virtual account of the trial
    (ADR la-prova-esegue-il-grafo-del-ciclo-con-porte-simulate).
    """

    def __init__(self, world: TrialWorld, exchange: TrialExchangePort) -> None:
        self._world = world
        self._exchange = exchange

    def execute(
        self,
        command: ReadCycleFlowCommand,  # noqa: ARG002 - the signature of the port: one trial has one flow
    ) -> CycleFlow:
        trial_flow = self._world.current
        account = self._exchange.account()
        return CycleFlow(
            trial_flow.flow.tenant_id,
            trial_flow.flow,
            TRIAL_EXCHANGE,
            TRIAL_EXCHANGE,
            trial_flow.since,
            _cycle_account(trial_flow, account),
            self._state(trial_flow, account),
            universe=self._world.refresh,
        )

    def _state(self, trial_flow: TrialFlow, account: TrialAccount) -> FlowState:
        flow = trial_flow.flow
        state = FlowState(
            flow_id=flow.id,
            currency=trial_flow.currency,
            allocated_capital=flow.configuration.assigned_capital,
            positions=account.positions,
            realized_pnl=account.realized_pnl,
            fees=account.fees,
            funding=account.funding,
            exit_plans=account.exit_plans,
        )
        limit = flow.configuration.consecutive_loss_limit
        if limit is None:
            return state
        return state.blocking(ReopeningBlock.in_force(limit, self._exchange.closed(), self._exchange.now()))


def _cycle_account(trial_flow: TrialFlow, account: TrialAccount) -> CycleAccount:
    positions = tuple(
        CyclePosition(
            held.asset,
            held.side,
            held.size,
            held.leverage,
            held.entry_price,
            held.mark_price,
            held.unrealized_pnl,
            None,
        )
        for held in account.positions
    )
    return CycleAccount(trial_flow.currency, account.available_margin, positions, account.balance)

"""ADR-ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti: the orders at limit still waiting are followed by a
use case of the orders context; the periodic check of the accounts follows them before it reconciles, with no
scheduled work of its own; the flows context concludes and cancels them through a port of its own, realized in the
orders context; a cycle concludes those of its flow before anything else, every event that stops the flow cancels them
before the rest, and who follows an order holds the account of the reconciliation.
"""

import inspect
from collections.abc import Callable
from pathlib import Path

import autotrading
from autotrading import bootstrap
from autotrading.adapters.outbound.worker.waiting_orders import WorkerWaitingOrdersAdapter
from autotrading.application.flows import ports as flow_ports
from autotrading.application.flows.archive_flow import ArchiveFlowUseCase
from autotrading.application.flows.change_flow_status import ChangeFlowStatusUseCase
from autotrading.application.flows.close_flow_positions import CloseFlowPositionsUseCase
from autotrading.application.flows.guard_flow_loss import GuardFlowLossUseCase
from autotrading.application.flows.reconcile_open_accounts import ReconcileOpenAccountsUseCase
from autotrading.application.flows.start_cycle_flow import StartCycleFlowUseCase
from autotrading.application.orders import ports as order_ports
from autotrading.application.orders.close_position import ClosePositionUseCase
from autotrading.application.orders.follow_waiting_orders import FollowWaitingOrdersUseCase, WaitingOrderRuns

APPLICATION = Path(autotrading.__file__).resolve().parent / "application"
FOLLOWING = "application/orders/follow_waiting_orders.py"
# What cancels the waiting orders of a flow before the rest, and the call each makes.
CANCELLING = {
    ChangeFlowStatusUseCase: "_waiting.cancel(",
    ArchiveFlowUseCase: "_waiting.cancel(",
    CloseFlowPositionsUseCase: "waiting.cancel(",
    GuardFlowLossUseCase: "_waiting.cancel(",
    ClosePositionUseCase: "_waiting.cancel_on(",
}


def comes_before(source: str, first: str, second: str) -> bool:
    """Whether the source names the first before the second, both present."""
    return first in source and second in source and source.index(first) < source.index(second)


def _parameters(method: Callable[..., object]) -> list[str]:
    return list(inspect.signature(method).parameters)


def test_the_waiting_orders_are_followed_by_a_use_case_of_the_orders_context() -> None:
    module = inspect.getmodule(FollowWaitingOrdersUseCase)

    assert module is not None
    assert module.__name__ == "autotrading.application.orders.follow_waiting_orders"
    assert (APPLICATION.parent / FOLLOWING).is_file()


def test_the_flows_context_concludes_and_cancels_through_a_port_of_its_own_realized_in_orders() -> None:
    for operation in ("conclude", "cancel"):
        port = getattr(flow_ports.WaitingOrdersPort, operation)
        assert _parameters(getattr(WaitingOrderRuns, operation)) == _parameters(port), operation
        assert _parameters(getattr(WorkerWaitingOrdersAdapter, operation)) == _parameters(port), operation
    by_asset = order_ports.WaitingOrdersCancellationPort.cancel_on
    assert _parameters(WorkerWaitingOrdersAdapter.cancel_on) == _parameters(by_asset)


def test_the_periodic_check_follows_the_waiting_orders_before_it_reconciles() -> None:
    check = inspect.getsource(ReconcileOpenAccountsUseCase._reconcile_apart)
    follow = flow_ports.AccountWaitingOrdersPort.follow

    assert _parameters(WaitingOrderRuns.follow) == _parameters(follow)
    assert comes_before(check, "self._waiting.follow(account_id)", "self._reconcile_unless_running(")
    # An account that had orders waiting is due whatever its interval.
    assert "if followed or self._is_due(account_id)" in check


def test_no_scheduled_work_of_its_own_follows_the_waiting_orders() -> None:
    scheduling = [path.name for path in APPLICATION.rglob("schedule_*.py") if "waiting" in path.name]
    composed = inspect.getsource(bootstrap.reconcile_open_accounts)

    assert scheduling == []
    assert "WaitingOrderRuns(waiting_orders_of(" in composed


def test_a_cycle_concludes_the_waiting_orders_of_its_flow_before_anything_else() -> None:
    start = inspect.getsource(StartCycleFlowUseCase.execute)

    assert comes_before(start, "self._waiting.conclude(flow_id)", "self._reconcile.execute(")


def test_every_event_that_stops_the_flow_cancels_its_waiting_orders() -> None:
    for use_case, call in CANCELLING.items():
        assert call in inspect.getsource(use_case), use_case.__name__


def test_who_follows_an_order_holds_the_account_of_the_reconciliation() -> None:
    follow = inspect.getsource(FollowWaitingOrdersUseCase.execute)
    composed = inspect.getsource(bootstrap.waiting_orders_of)

    assert "with self._guards.exclusion.hold(account_id):" in follow
    assert "SqlAlchemyAccountReconciliationLockAdapter(engine)" in composed


def test_an_order_of_the_calls_that_is_not_the_one_decided_is_found() -> None:
    reconciled_first = "self._reconcile.execute(command)\nself._waiting.conclude(flow_id)\n"

    assert not comes_before(reconciled_first, "self._waiting.conclude(flow_id)", "self._reconcile.execute(")
    assert not comes_before("self._reconcile.execute(command)\n", "self._waiting.conclude(flow_id)", "self._reconcile")

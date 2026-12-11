"""The start of a cycle: the orders at limit of its flow are concluded before anything else (R1.5.6, ADR
ordini-in-attesa-seguiti-dal-controllo-periodico-dei-conti).
"""

from typing import cast
from uuid import uuid4

import pytest

from autotrading.application.flows.errors import FlowNotFoundError
from autotrading.application.flows.read_cycle_flow import ReadCycleFlowUseCase
from autotrading.application.flows.read_round_trip_cost import ReadRoundTripCostUseCase
from autotrading.application.flows.start_cycle_flow import StartCycleFlowUseCase
from tests.fakes.waiting_order_runs import FakeWaitingOrdersAdapter
from tests.support.account_reconciliations import Bench
from tests.support.activity import READ_AT


class NeverReached:
    """What a cycle that stops at its reconciliation never asks."""

    def execute(self, *_: object) -> object:
        raise AssertionError


def test_the_waiting_orders_of_the_flow_are_concluded_before_its_account_is_reconciled() -> None:
    bench, waiting, flow_id = Bench(), FakeWaitingOrdersAdapter(run="concludi"), uuid4()
    start = StartCycleFlowUseCase(
        waiting,
        bench.for_cycle,
        cast("ReadCycleFlowUseCase", NeverReached()),
        cast("ReadRoundTripCostUseCase", NeverReached()),
    )

    # The reconciliation is the first to look for the flow: what was asked before it came before it.
    with pytest.raises(FlowNotFoundError):
        start.execute(flow_id, READ_AT)

    assert waiting.asked == [("concludi", flow_id, None)]
    assert bench.activity.read == []

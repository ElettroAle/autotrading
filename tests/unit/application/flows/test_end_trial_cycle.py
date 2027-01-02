"""The state of a trial at the end of a cycle is a new reading of its flow (R4.2.3)."""

from autotrading.application.flows.end_trial_cycle import EndTrialCycleUseCase
from autotrading.application.flows.read_cycle_flow import ReadCycleFlowCommand
from tests.fakes.cycle_flow_reader import FakeCycleFlowReaderAdapter
from tests.support.trial_cycle_flows import a_cycle_flow
from tests.support.trial_values import SINCE


def test_the_flow_is_read_again_and_the_executions_are_not_needed() -> None:
    flow = a_cycle_flow()
    reader = FakeCycleFlowReaderAdapter(flow)

    ended = EndTrialCycleUseCase(reader).execute(flow.flow.id.value, SINCE, executions=object())

    assert ended is flow
    assert reader.asked == [ReadCycleFlowCommand(flow.flow.id, SINCE, reconciled=False)]

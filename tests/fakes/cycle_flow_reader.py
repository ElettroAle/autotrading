"""Fake of the reading of the flow of a cycle: the flow the test decides, keeping what was asked."""

from dataclasses import dataclass, field

from autotrading.application.flows.read_cycle_flow import ReadCycleFlowCommand
from autotrading.domain.flows.cycle_flow import CycleFlow


@dataclass
class FakeCycleFlowReaderAdapter:
    flow: CycleFlow
    asked: list[ReadCycleFlowCommand] = field(default_factory=list)

    def execute(self, command: ReadCycleFlowCommand) -> CycleFlow:
        self.asked.append(command)
        return self.flow

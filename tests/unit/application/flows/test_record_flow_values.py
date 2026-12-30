"""The values of the flows of an account, from the reading the reconciliation already made (R2.2.8, ADR
valore-dei-flussi-registrato-dal-controllo-dei-conti)."""

from dataclasses import replace
from decimal import Decimal
from uuid import uuid4

import pytest

from autotrading.application.flows.errors import EquityReadingNotRecordedError
from autotrading.application.flows.record_flow_values import RecordFlowValuesCommand, RecordFlowValuesUseCase
from autotrading.domain.flows.equity_reading import EquityReading
from autotrading.domain.flows.flow import Flow
from autotrading.domain.flows.flow_status import FlowStatus
from autotrading.domain.flows.statistics_period import TimeWindow
from autotrading.domain.tenancy.tenant_id import TenantId
from tests.fakes.equity_readings import EquityReadingStore, InMemoryEquityReadingRepositoryAdapter
from tests.fakes.flow_ledger import InMemoryFlowLedgerAdapter
from tests.fakes.flow_repository import FlowStore, InMemoryFlowRepositoryAdapter
from tests.support.activity import READ_AT, a_position, an_activity
from tests.support.flows import a_configuration, a_flow

TENANT = TenantId.new()
ACCOUNT = uuid4()


class Bench:
    def __init__(self) -> None:
        self.flows = FlowStore()
        self.values = EquityReadingStore()
        self.readings = InMemoryEquityReadingRepositoryAdapter(self.values, TENANT)
        self.use_case = RecordFlowValuesUseCase(
            InMemoryFlowRepositoryAdapter(self.flows, TENANT), InMemoryFlowLedgerAdapter(), self.readings
        )

    def flow(self, asset: str, *, status: FlowStatus = FlowStatus.ACTIVE, capital: int = 300) -> Flow:
        configuration = replace(a_configuration(assets=(asset,)), allocated_capital=Decimal(capital))
        flow = a_flow(TENANT, account_id=ACCOUNT, status=status, configuration=configuration)
        self.flows.flows.append(flow)
        return flow

    def recorded(self, flow: Flow) -> list[EquityReading]:
        return self.readings.of_flow(flow.id.value, TimeWindow())


def test_every_flow_holding_the_account_gets_its_value_at_the_instant_of_the_reading() -> None:
    bench = Bench()
    open_flow = bench.flow("BTC")
    stopped = bench.flow("ETH", status=FlowStatus.STOPPED, capital=100)
    activity = an_activity(positions=(a_position("BTC", unrealized_pnl=Decimal(12)),))

    bench.use_case.execute(RecordFlowValuesCommand((open_flow, stopped), activity))

    assert bench.recorded(open_flow) == [EquityReading(open_flow.id.value, READ_AT, Decimal(312))]
    assert bench.recorded(stopped) == [EquityReading(stopped.id.value, READ_AT, Decimal(100))]


def test_an_archived_flow_gets_no_value() -> None:
    bench = Bench()
    archived = bench.flow("BTC", status=FlowStatus.ARCHIVED)

    bench.use_case.execute(RecordFlowValuesCommand((archived,), an_activity()))

    assert bench.recorded(archived) == []


def test_a_value_that_cannot_be_written_is_told_to_the_caller() -> None:
    bench = Bench()
    bench.values.failing = True

    with pytest.raises(EquityReadingNotRecordedError):
        bench.use_case.execute(RecordFlowValuesCommand((bench.flow("BTC"),), an_activity()))

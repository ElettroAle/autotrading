"""R2.2.8: the check of the accounts records the values of the flows from the reading it already makes, on the worker
composed with the fake adapters (ADR valore-dei-flussi-registrato-dal-controllo-dei-conti).
"""

from dataclasses import dataclass, field
from datetime import timedelta
from decimal import Decimal

import pytest
from pytest_bdd import scenarios, then, when

from autotrading.application.flows.reconcile_open_accounts import ReconcileOpenAccountsCommand
from autotrading.domain.flows.equity_reading import EquityReading
from autotrading.domain.flows.statistics_period import TimeWindow
from tests.fakes.equity_readings import InMemoryEquityReadingRepositoryAdapter
from tests.support.activity import a_position, an_activity
from tests.support.flow_cycles import FlowCycles, at

scenarios(
    "E2-dashboard-e-confronto/F2.2-monitoraggio/R2.2.8-equity-curve-piu-granulare/worker/R2.2.8-equity-curve-piu-granulare.feature"
)


@dataclass
class Check:
    """What the broker was asked by the check, and the values it left."""

    asked: dict[str, int] = field(default_factory=dict)
    values: list[EquityReading] = field(default_factory=list)


@pytest.fixture
def flow_cycles() -> FlowCycles:
    return FlowCycles()


@when("il controllo dei conti registra il valore dei flussi", target_fixture="check")
def records_the_values(flow_cycles: FlowCycles) -> Check:
    flow = flow_cycles.add_flow("anna", "alfa", assets=("BTC",), started="09:00")
    platform = flow_cycles.platform
    address = flow_cycles.credentials_of("alfa").value("account_address")
    platform.activity_reader.activities[address] = an_activity(
        positions=(a_position("BTC", margin=Decimal(20), unrealized_pnl=Decimal(3)),), read_at=at("10:00")
    )
    flow_cycles.run("alfa", "10:00")
    reader = platform.activity_reader
    asked_before = (len(reader.activity_readings), len(reader.readings), len(reader.fee_readings))
    flow_cycles.clock.current = at("10:00") + timedelta(minutes=30)
    flow_cycles.open_accounts_of(flow.tenant_id).execute(ReconcileOpenAccountsCommand())
    asked_after = (len(reader.activity_readings), len(reader.readings), len(reader.fee_readings))
    asked = {
        "stato": asked_after[0] - asked_before[0],
        "esecuzioni": asked_after[1] - asked_before[1],
        "commissioni": asked_after[2] - asked_before[2],
    }
    values = InMemoryEquityReadingRepositoryAdapter(platform.equity_readings, flow.tenant_id)
    return Check(asked, values.of_flow(flow.id.value, TimeWindow()))


@then("al broker del conto arrivano le stesse richieste di prima")
def the_same_requests(check: Check) -> None:
    assert len(check.values) == 1, "il controllo non ha registrato il valore del flusso"
    # One reading of the state and one of the new executions, as the reconciliation asked before the values existed.
    assert check.asked == {"stato": 1, "esecuzioni": 1, "commissioni": 0}
